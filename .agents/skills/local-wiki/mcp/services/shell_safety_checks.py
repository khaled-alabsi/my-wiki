"""Parse a shell command before it runs and report what would break the folder rules. A guard rail, not a sandbox:
a program such as python can still do anything its own code says, and the report can only judge what the command text shows."""

import re
from pathlib import Path

import bashlex

from models.command_check_handles import CommandCheckHandles
from models.server_context import ServerContext
from services import path_service

DENIED_PROGRAMS = {
    "sudo": "sudo runs as another user",
    "su": "su switches user",
    "doas": "doas runs as another user",
    "dd": "dd writes raw bytes past every folder rule",
    "mkfs": "mkfs formats a disk",
    "fdisk": "fdisk edits partitions",
    "diskutil": "diskutil manages disks",
    "shutdown": "shutdown stops the machine",
    "reboot": "reboot restarts the machine",
    "halt": "halt stops the machine",
    "launchctl": "launchctl changes system services",
    "systemctl": "systemctl changes system services",
    "crontab": "crontab schedules commands outside this session",
    "chown": "chown changes file ownership",
    "eval": "eval runs text that cannot be checked before it runs",
}
SHELL_PROGRAMS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
WRAPPER_PROGRAMS = {"env", "nohup", "time", "nice", "command", "exec", "caffeinate"}
# program -> which non-option arguments it changes: "all" or "last"
MUTATING_PROGRAMS = {
    "rm": "all", "rmdir": "all", "unlink": "all", "touch": "all", "mkdir": "all", "truncate": "all", "shred": "all",
    "tee": "all", "chmod": "all", "chgrp": "all", "mv": "all",
    "cp": "last", "ln": "last", "install": "last", "rsync": "last",
}
IN_PLACE_PROGRAMS = {"sed", "perl", "gsed"}
MUTATING_GIT_SUBCOMMANDS = {"add", "rm", "mv", "clean", "checkout", "reset", "restore", "switch", "commit", "merge",
                            "rebase", "pull", "stash", "apply", "am", "cherry-pick", "revert", "init", "clone", "worktree"}
OUTPUT_REDIRECTS = {">", ">>", ">|", "&>", "&>>"}
DEVICE_PATHS = {"/dev/null", "/dev/stdout", "/dev/stderr", "/dev/tty"}
URL_PATTERN = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://")
GLOB_CHARACTERS = "*?["


def _is_variable_word(word_node) -> bool:
    return any(part.kind in ("parameter", "commandsubstitution", "processsubstitution")
               for part in getattr(word_node, "parts", []))


def _is_path_like(text: str,
                  working_directory: Path) -> bool:
    if not text or text.startswith("-") or URL_PATTERN.match(text):
        return False
    # a bare name counts when it names an existing entry, which is how a symlink without a '/' is still caught
    candidate = working_directory / text
    is_path_like = ("/" in text or text.startswith(".") or text.startswith("~")
                    or candidate.exists() or candidate.is_symlink())

    return is_path_like


def _strip_glob(text: str) -> str:
    glob_index = min((text.index(character) for character in GLOB_CHARACTERS if character in text), default=None)
    if glob_index is None:
        return text
    stripped = text[:glob_index].rsplit("/", 1)[0] if "/" in text[:glob_index] else "."

    return stripped


def _check_path(walk: CommandCheckHandles,
                text: str,
                is_mutation: bool,
                program: str) -> None:
    if text in DEVICE_PATHS:
        return
    checked_text = _strip_glob(text)
    resolved = (walk.working_directory / Path(checked_text).expanduser()).resolve()
    area = path_service.find_access_area(walk.context, resolved)
    if area is None:
        walk.violations.append(f"{program}: '{text}' is outside the allowed folders")
        return
    if is_mutation and not area.is_writable:
        walk.violations.append(f"{program}: '{text}' is inside the read-only area {path_service.render_path(walk.context, area.path)}")
        return
    if is_mutation and program == "rm" and resolved in {candidate.path for candidate in walk.context.access_areas}:
        walk.violations.append(f"rm: '{text}' would delete the workspace root or a whole allowed folder")


def _check_word(walk: CommandCheckHandles,
                word_node,
                is_mutation: bool,
                program: str) -> None:
    text = word_node.word
    value = text.split("=", 1)[1] if text.startswith("-") and "=" in text else text
    if _is_variable_word(word_node):
        if is_mutation:
            walk.violations.append(f"{program}: '{text}' uses a variable or substitution; spell the path out so it can be checked")
        return
    if is_mutation or _is_path_like(value, walk.working_directory):
        _check_path(walk, value, is_mutation, program)


def _parse_nested_command(walk: CommandCheckHandles,
                          nested_command: str) -> None:
    nested_walk = CommandCheckHandles(walk.context, nested_command)
    nested_walk.working_directory = walk.working_directory
    _walk_command_text(nested_walk)
    walk.violations.extend(nested_walk.violations)


def _check_simple_command(walk: CommandCheckHandles,
                          command_node,
                          is_reading_stdin_from_pipe: bool) -> None:
    words = [part for part in command_node.parts if part.kind == "word"]
    redirects = [part for part in command_node.parts if part.kind == "redirect"]
    for redirect in redirects:
        if redirect.type in OUTPUT_REDIRECTS and hasattr(redirect.output, "word"):
            _check_word(walk, redirect.output, True, "redirect")
        elif redirect.type == "<" and hasattr(redirect.output, "word"):
            _check_word(walk, redirect.output, False, "redirect")
    while words and Path(words[0].word).name in WRAPPER_PROGRAMS:
        words = [word for word in words[1:] if "=" not in word.word or word.word.startswith("-")]
        if words and words[0].word.startswith("-"):
            words = words[1:]
    if not words:
        return
    program = Path(words[0].word).name
    arguments = words[1:]
    option_free_arguments = [word for word in arguments if not word.word.startswith("-")]
    if program in DENIED_PROGRAMS or program.startswith("mkfs"):
        walk.violations.append(f"{program}: refused, {DENIED_PROGRAMS.get(program, DENIED_PROGRAMS['mkfs'])}")
        return
    if program in SHELL_PROGRAMS:
        if "-c" in [word.word for word in arguments]:
            script_index = [word.word for word in arguments].index("-c") + 1
            if script_index < len(arguments):
                _parse_nested_command(walk, arguments[script_index].word)
            return
        if is_reading_stdin_from_pipe or not option_free_arguments:
            walk.violations.append(f"{program}: piping text into a shell cannot be checked before it runs")
            return
    if program == "xargs":
        walk.violations.append("xargs: its arguments come from input that cannot be checked before it runs")
        return
    if program == "find" and any(word.word in ("-delete", "-exec", "-execdir", "-ok") for word in arguments):
        walk.violations.append("find: -delete/-exec act on files that cannot be checked before it runs")
        return
    if program == "cd":
        target = option_free_arguments[0] if option_free_arguments else None
        if target is None or _is_variable_word(target):
            walk.violations.append("cd: spell the target folder out so it can be checked")
            return
        resolved = (walk.working_directory / Path(target.word).expanduser()).resolve()
        if path_service.find_access_area(walk.context, resolved) is None:
            walk.violations.append(f"cd: '{target.word}' is outside the allowed folders")
            return
        walk.working_directory = resolved
        return
    mutated_words = []
    if program in MUTATING_PROGRAMS:
        mutated_words = option_free_arguments if MUTATING_PROGRAMS[program] == "all" else option_free_arguments[-1:]
    elif program in IN_PLACE_PROGRAMS and any(word.word.startswith("-i") for word in arguments):
        mutated_words = option_free_arguments
    elif program == "git" and option_free_arguments and option_free_arguments[0].word in MUTATING_GIT_SUBCOMMANDS:
        _check_path(walk, ".", True, f"git {option_free_arguments[0].word}")
    for word in arguments:
        _check_word(walk, word, any(word is mutated for mutated in mutated_words), program)


def _visit_node(walk: CommandCheckHandles,
                node,
                is_reading_stdin_from_pipe: bool) -> None:
    if node.kind == "command":
        _check_simple_command(walk, node, is_reading_stdin_from_pipe)
        for part in node.parts:
            for nested in getattr(part, "parts", []):
                if nested.kind in ("commandsubstitution", "processsubstitution"):
                    _visit_node(walk, nested.command, False)
        return
    if node.kind == "pipeline":
        commands = [part for part in node.parts if part.kind != "pipe"]
        for index, command in enumerate(commands):
            _visit_node(walk, command, index > 0)
        return
    for child in list(getattr(node, "parts", [])) + list(getattr(node, "list", [])):
        if hasattr(child, "kind") and child.kind not in ("reservedword", "operator", "pipe"):
            _visit_node(walk, child, False)
    if node.kind == "word":
        for nested in getattr(node, "parts", []):
            if nested.kind in ("commandsubstitution", "processsubstitution"):
                _visit_node(walk, nested.command, False)


def _walk_command_text(walk: CommandCheckHandles) -> None:
    try:
        trees = bashlex.parse(walk.command)
    except Exception as error:
        walk.violations.append(f"could not parse the command ({error}); write it in plain shell syntax")
        return
    for tree in trees:
        _visit_node(walk, tree, False)


def find_shell_violations(context: ServerContext,
                          command: str) -> list[str]:
    """List every reason the command breaks the folder rules or runs something unsafe; an empty list means it may run."""

    walk = CommandCheckHandles(context, command)
    _walk_command_text(walk)
    violations = list(dict.fromkeys(walk.violations))

    return violations
