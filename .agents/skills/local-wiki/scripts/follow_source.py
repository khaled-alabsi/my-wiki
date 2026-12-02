#!/usr/bin/env python3
"""Follow code-analysis folders that stay in their repositories, and hand the worker only what changed.

A followed folder is never copied into the vault and never moved. The vault keeps, per repository, a
copy of every followed file's sections as they were when the worker last filed them, under
`.wiki/followed-sources/<repository>/`. `next` compares the folder on disk with that copy and gives
the worker one file at a time: a new file whole, a changed file as only its new and changed
sections, a removed file as the list of notes it fed. `done` records the file as filed.

Where each repository's folder sits differs per machine, so its path is kept in the git-ignored
`.wiki/followed-paths.local.json`; everything else is committed, so a second machine never files the
same section twice.

`done` also writes the repository and module into each derived note's `code-sources` frontmatter
key, and touches no other byte of the note. The path of the analysis file is never written there.

`.wiki/follow-progress.md` is rewritten by every command that changes the state: done, pending and
skipped files per repository and module, and the file `next` gives.

Commands: add, list, next, old, done, skip, redo, status, check
"""

import argparse
import hashlib
import json
import os
import re
import sys
import unicodedata
from datetime import date

STATE_DIRECTORY = os.path.join(".wiki", "followed-sources")
LOCAL_PATHS_FILE = os.path.join(".wiki", "followed-paths.local.json")
PROGRESS_FILE = os.path.join(".wiki", "follow-progress.md")
DELTA_DIRECTORY = os.path.join(".wiki", ".second-pass", "follow")
TEXT_SUFFIXES = {".md", ".markdown", ".txt", ".mmd", ".json", ".yaml", ".yml", ".csv"}
MARKDOWN_SUFFIXES = {".md", ".markdown"}
MODULE_RULES = ("folder", "file")
CODE_SOURCES_KEY = "code-sources"
START_SECTION_KEY = "(start)"
WHOLE_FILE_KEY = "(whole file)"
HEADING_PATTERN = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FENCE_PATTERN = re.compile(r"^\s*(```|~~~)")
FRONT_MATTER_KEY_PATTERN = re.compile(r"^([A-Za-z0-9_-]+)\s*:")


class FollowError(Exception):
    """A request this script refuses, with the reason the worker reads."""


def slugify(name):
    """A folder or file name from free text: ascii, lowercase, kebab-case, never empty."""
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()

    return text or "source"


def _hash_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _read_json(path, empty):
    try:
        with open(path, encoding="utf-8-sig") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return empty


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary_path = path + ".tmp"
    with open(temporary_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    os.replace(temporary_path, path)


def _read_text(path):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return handle.read().replace("\r\n", "\n")


def _write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary_path = path + ".tmp"
    with open(temporary_path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    os.replace(temporary_path, path)


def split_sections(text, is_markdown):
    """Cut a file into sections at its headings, outside code blocks: [{key, heading_lines, text}].

    A key is the heading path ("Module > Endpoints > GET /x"); a key seen twice gets " (2)". Text
    before the first heading is the "(start)" section. A file that is not markdown is one section.
    """
    if not is_markdown:
        return [{"key": WHOLE_FILE_KEY, "heading_lines": [], "text": text}]

    # 1. Find every heading line outside a fenced code block.
    line_list = text.split("\n")
    heading_list = []
    open_fence = ""
    for index, line in enumerate(line_list):
        fence_match = FENCE_PATTERN.match(line)
        if fence_match:
            marker = fence_match.group(1)
            open_fence = "" if open_fence == marker else (open_fence or marker)
            continue
        heading_match = None if open_fence else HEADING_PATTERN.match(line)
        if heading_match:
            heading_list.append((index, len(heading_match.group(1)), heading_match.group(2)))

    # 2. Give each heading its path of ancestor headings, and each section its lines.
    section_list = []
    if not heading_list or heading_list[0][0] > 0:
        first_heading_index = heading_list[0][0] if heading_list else len(line_list)
        start_text = "\n".join(line_list[:first_heading_index])
        if start_text.strip():
            section_list.append({"key": START_SECTION_KEY, "heading_lines": [], "text": start_text})
    ancestor_list = []
    seen_key_count_dict = {}
    for position, (index, level, title) in enumerate(heading_list):
        ancestor_list = [ancestor for ancestor in ancestor_list if ancestor[0] < level]
        heading_lines = [line_list[ancestor[2]] for ancestor in ancestor_list]
        path_title_list = [ancestor[1] for ancestor in ancestor_list] + [title]
        key = " > ".join(path_title_list)
        seen_key_count_dict[key] = seen_key_count_dict.get(key, 0) + 1
        if seen_key_count_dict[key] > 1:
            key = "%s (%d)" % (key, seen_key_count_dict[key])
        end_index = heading_list[position + 1][0] if position + 1 < len(heading_list) else len(line_list)
        section_text = "\n".join(line_list[index:end_index])
        section_list.append({"key": key, "heading_lines": heading_lines, "text": section_text})
        ancestor_list.append((level, title, index))

    return section_list


def _hash_section(section):
    trimmed_text = "\n".join(line.rstrip() for line in section["text"].strip("\n").split("\n"))

    return _hash_text(trimmed_text)


def _locate_repository_directory(vault, repository):
    return os.path.join(vault, STATE_DIRECTORY, slugify(repository))


def _locate_file_state(vault, repository, relative_file):
    return os.path.join(_locate_repository_directory(vault=vault, repository=repository), "files",
                        slugify(relative_file.replace("/", "--")) + ".json")


def _load_repository_dict(vault):
    """Every followed repository's committed settings, by repository name."""
    state_root = os.path.join(vault, STATE_DIRECTORY)
    repository_dict = {}
    if not os.path.isdir(state_root):
        return repository_dict
    for entry in sorted(os.listdir(state_root)):
        settings = _read_json(path=os.path.join(state_root, entry, "source.json"), empty=None)
        if settings:
            repository_dict[settings["repository"]] = settings

    return repository_dict


def _load_file_state_dict(vault, repository):
    """Every recorded file of one repository, by its path inside the followed folder."""
    files_directory = os.path.join(_locate_repository_directory(vault=vault, repository=repository), "files")
    state_dict = {}
    if not os.path.isdir(files_directory):
        return state_dict
    for entry in sorted(os.listdir(files_directory)):
        if entry.endswith(".json"):
            state = _read_json(path=os.path.join(files_directory, entry), empty=None)
            if state:
                state_dict[state["file"]] = state

    return state_dict


def _find_folder(vault, repository):
    folder = _read_json(path=os.path.join(vault, LOCAL_PATHS_FILE), empty={}).get(repository)
    if not folder:
        raise FollowError("no folder is set on this machine for '%s': run "
                          "follow_source.py add %s --path <its analysis folder>" % (repository, repository))
    if not os.path.isdir(folder):
        raise FollowError("the folder set for '%s' is not there: %s" % (repository, folder))

    return folder


def _list_followed_files(folder):
    """Every text file under the followed folder, as a path inside it with `/`, sorted."""
    relative_file_list = []
    for directory, directory_list, file_list in os.walk(folder):
        directory_list[:] = sorted(name for name in directory_list if not name.startswith("."))
        for name in file_list:
            if name.startswith(".") or os.path.splitext(name)[1].lower() not in TEXT_SUFFIXES:
                continue
            relative_path = os.path.relpath(os.path.join(directory, name), folder)
            relative_file_list.append(relative_path.replace(os.sep, "/"))

    return sorted(relative_file_list)


def find_module(relative_file, module_rule):
    """The module a file belongs to: its top folder (rule "folder"), or its own name."""
    part_list = relative_file.split("/")
    if module_rule == "folder" and len(part_list) > 1:
        return part_list[0]

    return os.path.splitext(part_list[-1])[0]


def _describe_file(folder, relative_file, state):
    """What the worker must do with one file now: new, changed, unchanged, skipped or removed."""
    full_path = os.path.join(folder, relative_file)
    if not os.path.isfile(full_path):
        return {"file": relative_file, "status": "removed"}
    text = _read_text(full_path)
    file_hash = _hash_text(text)
    if state is None:
        status = "new"
    elif state.get("redo"):
        status = "redo"
    elif state.get("file_sha256") == file_hash:
        status = "unchanged"
    elif state.get("skipped_sha256") == file_hash:
        status = "skipped"
    else:
        status = "changed"

    return {"file": relative_file, "status": status, "text": text, "file_sha256": file_hash}


def _collect_repository_rows(vault, repository, settings):
    """One described row per file, the recorded ones that left the folder included."""
    folder = _find_folder(vault=vault, repository=repository)
    state_dict = _load_file_state_dict(vault=vault, repository=repository)
    relative_file_set = set(_list_followed_files(folder)) | set(state_dict)
    row_list = []
    for relative_file in sorted(relative_file_set):
        row = _describe_file(folder=folder, relative_file=relative_file, state=state_dict.get(relative_file))
        row["repository"] = repository
        row["module"] = (state_dict.get(relative_file) or {}).get("module") or find_module(
            relative_file=relative_file, module_rule=settings.get("module_rule", "folder"))
        row["state"] = state_dict.get(relative_file)
        row_list.append(row)

    return row_list


def _compare_sections(row):
    """The sections of a changed file that are new, changed and removed, against the recorded copy."""
    is_markdown = os.path.splitext(row["file"])[1].lower() in MARKDOWN_SUFFIXES
    current_section_list = split_sections(text=row["text"], is_markdown=is_markdown)
    recorded_hash_dict = {section["key"]: section["sha256"] for section in row["state"].get("sections", [])}
    new_key_list, changed_key_list = [], []
    for section in current_section_list:
        if section["key"] not in recorded_hash_dict:
            new_key_list.append(section["key"])
        elif recorded_hash_dict[section["key"]] != _hash_section(section):
            changed_key_list.append(section["key"])
    current_key_set = {section["key"] for section in current_section_list}
    removed_key_list = [key for key in recorded_hash_dict if key not in current_key_set]

    return current_section_list, new_key_list, changed_key_list, removed_key_list


def _render_delta(section_list, wanted_key_set):
    """The wanted sections in file order, each under its ancestor headings not already written."""
    output_line_list = []
    written_heading_set = set()
    for section in section_list:
        if section["key"] not in wanted_key_set:
            continue
        for heading_line in section["heading_lines"]:
            if heading_line not in written_heading_set:
                output_line_list.append(heading_line)
                output_line_list.append("")
                written_heading_set.add(heading_line)
        output_line_list.append(section["text"].strip("\n"))
        output_line_list.append("")

    return "\n".join(output_line_list)


def _write_delta(vault, row, text):
    delta_path = os.path.join(vault, DELTA_DIRECTORY, slugify(row["repository"]), row["file"] + ".delta.md")
    _write_text(path=delta_path, text=text)

    return os.path.relpath(delta_path, vault).replace(os.sep, "/")


def _build_work_item(vault, row, is_full):
    """What `next` hands the worker for one pending file, with its delta written to disk."""
    item = {"repository": row["repository"], "module": row["module"], "file": row["file"],
            "status": row["status"]}
    if row["status"] == "removed":
        item["notes_it_fed"] = row["state"].get("derived_notes", [])
        item["sections_removed"] = [section["key"] for section in row["state"].get("sections", [])]
        return item
    is_markdown = os.path.splitext(row["file"])[1].lower() in MARKDOWN_SUFFIXES
    if row["status"] in ("new", "redo") or is_full:
        section_list = split_sections(text=row["text"], is_markdown=is_markdown)
        delta_text = row["text"]
        item["sections_new"] = [section["key"] for section in section_list]
    else:
        section_list, new_key_list, changed_key_list, removed_key_list = _compare_sections(row)
        delta_text = _render_delta(section_list=section_list,
                                   wanted_key_set=set(new_key_list) | set(changed_key_list))
        item["sections_new"] = new_key_list
        item["sections_changed"] = changed_key_list
        item["sections_removed"] = removed_key_list
        item["notes_it_fed"] = row["state"].get("derived_notes", [])
    item["delta"] = _write_delta(vault=vault, row=row, text=delta_text)
    item["delta_lines"] = delta_text.count("\n") + 1

    return item


def _is_pending(row):
    return row["status"] in ("new", "changed", "redo", "removed")


def _render_progress(vault, rows_by_repository, next_item):
    """The progress page: done, pending and skipped files per repository and module."""
    line_list = ["# Follow progress", "",
                 "Rewritten by `follow_source.py` after every change; never edit it by hand.", ""]
    total_done, total_count = 0, 0
    for repository, row_list in rows_by_repository.items():
        line_list += ["## %s" % repository, "", "| Module | Done | Pending | Skipped |", "|---|---|---|---|"]
        module_list = sorted({row["module"] for row in row_list})
        for module in module_list:
            module_row_list = [row for row in row_list if row["module"] == module]
            done_count = sum(1 for row in module_row_list if row["status"] == "unchanged")
            pending_count = sum(1 for row in module_row_list if _is_pending(row))
            skipped_count = sum(1 for row in module_row_list if row["status"] == "skipped")
            line_list.append("| %s | %d of %d | %d | %d |" % (module, done_count, len(module_row_list),
                                                             pending_count, skipped_count))
            total_done += done_count
            total_count += len(module_row_list)
        line_list.append("")
    line_list.append("Done: %d of %d files." % (total_done, total_count))
    if next_item:
        line_list.append("Next: %s, %s (%s)." % (next_item["repository"], next_item["file"], next_item["status"]))
    else:
        line_list.append("Next: nothing, every followed file is filed.")
    _write_text(path=os.path.join(vault, PROGRESS_FILE), text="\n".join(line_list) + "\n")


def _collect_all_rows(vault, only_repository):
    repository_dict = _load_repository_dict(vault)
    if only_repository and only_repository not in repository_dict:
        raise FollowError("'%s' is not followed; follow_source.py list shows what is" % only_repository)
    rows_by_repository = {}
    for repository, settings in repository_dict.items():
        if only_repository and repository != only_repository:
            continue
        rows_by_repository[repository] = _collect_repository_rows(vault=vault, repository=repository,
                                                                  settings=settings)

    return rows_by_repository


def refresh_progress(vault):
    """Rewrite the progress page from the folders and the recorded state; return the first pending row."""
    rows_by_repository = _collect_all_rows(vault=vault, only_repository="")
    pending_row_list = [row for row_list in rows_by_repository.values() for row in row_list if _is_pending(row)]
    first_pending_row = pending_row_list[0] if pending_row_list else None
    _render_progress(vault=vault, rows_by_repository=rows_by_repository, next_item=first_pending_row)

    return first_pending_row


def _list_note_lines_with(lines, key):
    """(start, end) of a key's lines in a frontmatter block, end exclusive; (-1, -1) when absent."""
    for index, line in enumerate(lines):
        match = FRONT_MATTER_KEY_PATTERN.match(line)
        if match and match.group(1) == key:
            end = index + 1
            while end < len(lines) and (lines[end].startswith(" ") or lines[end].startswith("\t")
                                        or lines[end].startswith("-")):
                end += 1
            return index, end

    return -1, -1


def with_code_source(text, entry):
    """The note's text with `entry` in its code-sources list; no other byte of the note changes."""
    line_list = text.split("\n")
    if not line_list or line_list[0].strip() != "---":
        return "---\n%s:\n  - %s\n---\n%s" % (CODE_SOURCES_KEY, entry, text)
    close_index = next((index for index in range(1, len(line_list)) if line_list[index].strip() in ("---", "...")),
                       -1)
    if close_index < 0:
        raise FollowError("the note's frontmatter is opened with --- and never closed")
    block_list = line_list[1:close_index]
    start, end = _list_note_lines_with(lines=block_list, key=CODE_SOURCES_KEY)
    if start < 0:
        block_list += ["%s:" % CODE_SOURCES_KEY, "  - %s" % entry]
    else:
        inline_value = block_list[start].split(":", 1)[1].strip()
        item_list = [item.strip().strip("'\"") for item in inline_value.strip("[]").split(",") if item.strip()]
        item_list += [line.strip()[1:].strip().strip("'\"") for line in block_list[start + 1:end]
                      if line.strip().startswith("-")]
        if entry in item_list:
            return text
        item_list.append(entry)
        block_list[start:end] = ["%s:" % CODE_SOURCES_KEY] + ["  - %s" % item for item in item_list]

    return "\n".join(["---"] + block_list + line_list[close_index:])


def _render_code_source(repository, module):
    return "%s / %s" % (repository, module) if module else repository


def add_repository(vault, repository, folder, module_rule):
    """Follow a repository's analysis folder: its settings are committed, its path stays on this machine."""
    if module_rule not in MODULE_RULES:
        raise FollowError("--module-from is one of: %s" % ", ".join(MODULE_RULES))
    absolute_folder = os.path.abspath(os.path.expanduser(folder))
    if not os.path.isdir(absolute_folder):
        raise FollowError("not a folder: %s" % absolute_folder)
    settings_path = os.path.join(_locate_repository_directory(vault=vault, repository=repository), "source.json")
    settings = _read_json(path=settings_path, empty={}) or {"repository": repository}
    settings["module_rule"] = module_rule
    _write_json(path=settings_path, data=settings)
    local_path_dict = _read_json(path=os.path.join(vault, LOCAL_PATHS_FILE), empty={})
    local_path_dict[repository] = absolute_folder
    _write_json(path=os.path.join(vault, LOCAL_PATHS_FILE), data=local_path_dict)
    refresh_progress(vault)

    return settings


def find_next(vault, only_repository, is_full):
    """The next file to file, across every followed repository, with its delta written to disk."""
    rows_by_repository = _collect_all_rows(vault=vault, only_repository=only_repository)
    pending_row_list = [row for row_list in rows_by_repository.values() for row in row_list if _is_pending(row)]
    item = None
    if pending_row_list:
        item = _build_work_item(vault=vault, row=pending_row_list[0], is_full=is_full)
        item["pending_files"] = len(pending_row_list)
    refresh_progress(vault)

    return item


def show_old_section(vault, repository, relative_file, section_key):
    """The text a section had when the file was last filed; with no section, the recorded keys."""
    state = _read_json(path=_locate_file_state(vault=vault, repository=repository, relative_file=relative_file),
                       empty=None)
    if state is None:
        raise FollowError("'%s' of '%s' was never filed" % (relative_file, repository))
    if not section_key:
        return "\n".join(section["key"] for section in state.get("sections", []))
    for section in state.get("sections", []):
        if section["key"] == section_key:
            return section["text"]
    raise FollowError("no section '%s' was recorded for '%s'" % (section_key, relative_file))


def record_done(vault, repository, relative_file, note_list, module):
    """Record a file as filed: its sections as they are now, the notes it fed, their code-sources line."""
    settings = _load_repository_dict(vault).get(repository)
    if settings is None:
        raise FollowError("'%s' is not followed; follow_source.py list shows what is" % repository)
    folder = _find_folder(vault=vault, repository=repository)
    state_path = _locate_file_state(vault=vault, repository=repository, relative_file=relative_file)
    full_path = os.path.join(folder, relative_file)

    # 1. A file that left the folder: drop its record once its notes were checked.
    if not os.path.isfile(full_path):
        if not os.path.isfile(state_path):
            raise FollowError("'%s' is neither in the folder nor recorded" % relative_file)
        os.remove(state_path)
        refresh_progress(vault)
        return {"file": relative_file, "status": "removed record"}
    if not note_list:
        raise FollowError("done needs the notes this file fed: --derived <note> <note> ...")

    # 2. Every derived note exists, and carries the repository and module in its frontmatter.
    previous_state = _read_json(path=state_path, empty={}) or {}
    chosen_module = module or previous_state.get("module") or find_module(
        relative_file=relative_file, module_rule=settings.get("module_rule", "folder"))
    entry = _render_code_source(repository=repository, module=chosen_module)
    normalized_note_list = [note.replace(os.sep, "/").lstrip("./") if note.startswith("./") else
                            note.replace(os.sep, "/") for note in note_list]
    missing_note_list = [note for note in normalized_note_list if not os.path.isfile(os.path.join(vault, note))]
    if missing_note_list:
        raise FollowError("these notes are not in the vault: %s" % ", ".join(missing_note_list))
    for note in normalized_note_list:
        note_path = os.path.join(vault, note)
        text = _read_text(note_path)
        updated_text = with_code_source(text=text, entry=entry)
        if updated_text != text:
            _write_text(path=note_path, text=updated_text)

    # 3. The file's sections as they are now become the copy the next change is compared with.
    text = _read_text(full_path)
    is_markdown = os.path.splitext(relative_file)[1].lower() in MARKDOWN_SUFFIXES
    section_list = split_sections(text=text, is_markdown=is_markdown)
    derived_note_list = sorted(set(previous_state.get("derived_notes", [])) | set(normalized_note_list))
    state = {"file": relative_file, "module": chosen_module, "file_sha256": _hash_text(text),
             "done_at": date.today().isoformat(), "derived_notes": derived_note_list,
             "sections": [{"key": section["key"], "sha256": _hash_section(section), "text": section["text"]}
                          for section in section_list]}
    _write_json(path=state_path, data=state)
    refresh_progress(vault)

    return {"file": relative_file, "module": chosen_module, "code_source": entry,
            "sections": len(section_list), "derived_notes": derived_note_list}


def record_skip(vault, repository, relative_file, reason):
    """Leave a file out until it changes again, with the reason the progress page and report give."""
    folder = _find_folder(vault=vault, repository=repository)
    full_path = os.path.join(folder, relative_file)
    if not os.path.isfile(full_path):
        raise FollowError("not in the folder: %s" % relative_file)
    state_path = _locate_file_state(vault=vault, repository=repository, relative_file=relative_file)
    state = _read_json(path=state_path, empty={}) or {"file": relative_file}
    state["skipped_sha256"] = _hash_text(_read_text(full_path))
    state["skipped_reason"] = reason
    state.pop("redo", None)
    _write_json(path=state_path, data=state)
    refresh_progress(vault)

    return state


def record_redo(vault, repository, relative_file):
    """Hand recorded files back to `next` whole, even when they did not change."""
    state_dict = _load_file_state_dict(vault=vault, repository=repository)
    chosen_file_list = [relative_file] if relative_file else list(state_dict)
    for chosen_file in chosen_file_list:
        state = state_dict.get(chosen_file)
        if state is None:
            raise FollowError("'%s' of '%s' was never filed" % (chosen_file, repository))
        state["redo"] = True
        _write_json(path=_locate_file_state(vault=vault, repository=repository, relative_file=chosen_file),
                    data=state)
    refresh_progress(vault)

    return chosen_file_list


def check_notes(vault):
    """Every recorded derived note still exists and carries its code-sources entry."""
    problem_list = []
    for repository in _load_repository_dict(vault):
        for relative_file, state in _load_file_state_dict(vault=vault, repository=repository).items():
            entry = _render_code_source(repository=repository, module=state.get("module"))
            for note in state.get("derived_notes", []):
                note_path = os.path.join(vault, note)
                if not os.path.isfile(note_path):
                    problem_list.append("missing note: %s (fed by %s, %s)" % (note, repository, relative_file))
                elif with_code_source(text=_read_text(note_path), entry=entry) != _read_text(note_path):
                    problem_list.append("no code-sources entry '%s': %s" % (entry, note))

    return problem_list


def _print_item(item, as_json):
    if as_json:
        print(json.dumps(item, indent=2, ensure_ascii=False))
        return
    if item is None:
        print("nothing to file: every followed file is filed")
        return
    print("%s, module %s: %s (%s), %d file(s) pending" % (item["repository"], item["module"], item["file"],
                                                         item["status"], item["pending_files"]))
    for label in ("sections_new", "sections_changed", "sections_removed", "notes_it_fed"):
        if item.get(label):
            print("  %s: %s" % (label.replace("_", " "), "; ".join(item[label])))
    if item.get("delta"):
        print("  read: %s (%d lines)" % (item["delta"], item["delta_lines"]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--vault", default=".")
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser("add", help="follow a repository's analysis folder, or set its folder on this machine")
    p_add.add_argument("repository")
    p_add.add_argument("--path", required=True, help="the analysis folder on this machine")
    p_add.add_argument("--module-from", default="folder", choices=MODULE_RULES,
                       help="folder: a file's top folder is its module; file: each file is its own module")

    sub.add_parser("list", help="the followed repositories and their folders on this machine")

    p_next = sub.add_parser("next", help="the next file to file, with only what changed written to read")
    p_next.add_argument("repository", nargs="?", default="")
    p_next.add_argument("--full", action="store_true", help="hand a changed file over whole")
    p_next.add_argument("--json", action="store_true")

    p_old = sub.add_parser("old", help="a section's text from when its file was last filed")
    p_old.add_argument("repository")
    p_old.add_argument("file")
    p_old.add_argument("--section", default="", help="its key, as next printed it; none lists the keys")

    p_done = sub.add_parser("done", help="record a file as filed, with the notes it fed")
    p_done.add_argument("repository")
    p_done.add_argument("file")
    p_done.add_argument("--derived", action="extend", nargs="+", default=[], help="notes it fed")
    p_done.add_argument("--module", default="", help="the module's name, when the folder name is not it")

    p_skip = sub.add_parser("skip", help="leave a file out until it changes again")
    p_skip.add_argument("repository")
    p_skip.add_argument("file")
    p_skip.add_argument("--reason", required=True)

    p_redo = sub.add_parser("redo", help="file recorded files again, whole")
    p_redo.add_argument("repository")
    p_redo.add_argument("file", nargs="?", default="")

    sub.add_parser("status", help="rewrite .wiki/follow-progress.md and print it")
    sub.add_parser("check", help="every derived note exists and carries its code-sources entry")

    args = parser.parse_args(sys.argv[1:] if argv is None else list(argv))
    vault = os.path.abspath(args.vault)
    try:
        return _run_command(vault=vault, args=args)
    except FollowError as error:
        print("refused: %s" % error, file=sys.stderr)
        return 2


def _run_command(vault, args):
    if args.command == "add":
        settings = add_repository(vault=vault, repository=args.repository, folder=args.path,
                                  module_rule=args.module_from)
        print("following %s, modules from each file's %s" % (settings["repository"], settings["module_rule"]))
    elif args.command == "list":
        local_path_dict = _read_json(path=os.path.join(vault, LOCAL_PATHS_FILE), empty={})
        for repository, settings in _load_repository_dict(vault).items():
            print("%-30s modules from %-6s folder: %s" % (repository, settings.get("module_rule", "folder"),
                                                           local_path_dict.get(repository, "not set here")))
    elif args.command == "next":
        _print_item(item=find_next(vault=vault, only_repository=args.repository, is_full=args.full),
                    as_json=args.json)
    elif args.command == "old":
        print(show_old_section(vault=vault, repository=args.repository, relative_file=args.file,
                               section_key=args.section))
    elif args.command == "done":
        print(json.dumps(record_done(vault=vault, repository=args.repository, relative_file=args.file,
                                     note_list=args.derived, module=args.module), indent=2, ensure_ascii=False))
    elif args.command == "skip":
        record_skip(vault=vault, repository=args.repository, relative_file=args.file, reason=args.reason)
        print("skipped until it changes: %s" % args.file)
    elif args.command == "redo":
        file_list = record_redo(vault=vault, repository=args.repository, relative_file=args.file)
        print("%d file(s) will be handed over whole" % len(file_list))
    elif args.command == "status":
        refresh_progress(vault)
        print(_read_text(os.path.join(vault, PROGRESS_FILE)), end="")
    else:
        problem_list = check_notes(vault)
        for problem in problem_list:
            print(problem)
        print("follow check: %d problem(s)" % len(problem_list))
        return 1 if problem_list else 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
