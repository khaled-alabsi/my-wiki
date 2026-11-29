"""Run one of the vault's own scripts and hand back what it said, exit code included.

Every wiki capability this server exposes is already implemented by a script under
`<vault>/.agents/skills/local-wiki/scripts/`. This service is the single place that launches one, so
the timeout, the output cap and the "a refusal carries its own fix" rule are decided once.
"""

import json
import subprocess

from models.script_result import ScriptResult
from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError
from utils import output_utils

# How argparse opens the message of a call it rejected.
USAGE_PREFIX = "usage:"
NARROW_HINT = "ask for less: a smaller limit, a narrower scope or path, or a more specific pattern"


def build_script_fault_fix(script_name: str) -> str:
    """The fix line for a script that failed on its own. A model on these tools has no shell, so a command line helps nobody."""

    return (f"this is a fault in the vault's {script_name}, not in your call, and repeating the call will not change it: "
            f"report_problem(kind='other', summary='{script_name} failed', detail='<the message above>'), then tell the user")


def run_script(context: ServerContext,
               script_name: str,
               arguments: list[str],
               timeout_s: float | None = None) -> ScriptResult:
    """Run a vault script, never raising on a non-zero exit: the caller decides which codes are refusals."""

    script_path = context.scripts_directory / script_name
    if not script_path.is_file():
        raise WorkspaceError(f"this vault has no {script_name}; its local skill is incomplete",
                             f"reinstall the local skill, or run the wiki skill's enhance mode against {context.root}")
    limit = timeout_s or context.command_timeout_s
    try:
        completed = subprocess.run([context.python_executable, str(script_path), *arguments],
                                   cwd=str(context.root), capture_output=True, text=True, timeout=limit)
    except subprocess.TimeoutExpired as error:
        # A hang must reach the model as something it can act on, not as a crash it cannot see.
        raise WorkspaceError(f"{script_name} did not finish within {limit:g} s and was stopped",
                             "narrow the request with a smaller limit or a scope; if it still does not finish, tell the user "
                             f"the vault's {script_name} hangs") from error
    # Returned whole: a caller that parses the output needs all of it, and fits the answer afterwards.
    stdout = completed.stdout.rstrip("\n")
    stderr = completed.stderr.strip()

    return ScriptResult(exit_code=completed.returncode, stdout=stdout, stderr=stderr)


def run_script_for_text(context: ServerContext,
                        script_name: str,
                        arguments: list[str],
                        ok_codes: tuple[int, ...] = (0,),
                        narrow_hint: str = NARROW_HINT) -> str:
    """Run a script and return its output fitted to the answer cap, turning any other exit code into a refusal that carries the script's own words."""

    result = run_script(context, script_name, arguments)
    if result.exit_code not in ok_codes:
        # A code the caller did not expect is the script failing, not the script answering. The
        # script's own words go through; the fix line sends the model somewhere it can actually go.
        message = result.stderr or result.stdout or f"exit code {result.exit_code}"
        if message.lstrip().startswith(USAGE_PREFIX):
            # The script's argument parser turned the call down. That is a wrong value in the call, never a fault in the script.
            rejection = message.strip().splitlines()[-1]
            raise WorkspaceError(f"an argument of this call was rejected: {rejection}",
                                 "correct the argument the message names and call again; the allowed values are in the message")
        raise WorkspaceError(message, build_script_fault_fix(script_name))

    return output_utils.fit_answer(result.stdout, context.max_output_chars, narrow_hint)


def run_script_for_json(context: ServerContext,
                        script_name: str,
                        arguments: list[str],
                        ok_codes: tuple[int, ...] = (0,)) -> dict | list:
    """Run a script that was asked for --json and parse what it printed."""

    text = run_script_for_text(context, script_name, arguments, ok_codes)
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise WorkspaceError(f"{script_name} did not return JSON: {error}",
                             f"this is a defect in {script_name}, not in the call; report it with report_problem") from error
