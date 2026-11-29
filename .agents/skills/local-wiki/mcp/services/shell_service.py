import os
import shutil
import signal
import subprocess

from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError
from services import shell_safety_checks
from utils import output_utils
from utils import sandbox_profile_utils


def build_guarded_arguments(context: ServerContext,
                            command: str) -> list[str]:
    """Check the command against the shell guard and return the argument list that runs it, sandboxed where possible."""

    if not command.strip():
        raise WorkspaceError("command is empty", "run_command(command='<shell command>')")
    arguments = ["/bin/sh", "-c", command]
    if context.is_shell_guarded:
        violations = shell_safety_checks.find_shell_violations(context, command)
        if violations:
            raise WorkspaceError("command refused before running: " + "; ".join(violations)
                                 + ". Do not rephrase it to get around these rules", "tell the user what was refused and why")
        sandbox_executable = shutil.which("sandbox-exec")
        if sandbox_executable:
            # the kernel refuses writes the parser cannot see, e.g. a python one-liner opening a read-only file
            arguments = [sandbox_executable, "-p", sandbox_profile_utils.build_write_sandbox_profile(context), *arguments]

    return arguments


def run_command(context: ServerContext,
                command: str,
                timeout_s: float | None) -> str:
    """Run a shell command with the workspace root as working directory; returns the combined output, then the exit code."""

    arguments = build_guarded_arguments(context, command)
    effective_timeout_s = context.command_timeout_s if timeout_s is None else min(timeout_s, context.command_timeout_s)
    # its own process group, so a timeout kills the children holding the pipe open, not just the shell
    process = subprocess.Popen(arguments,
                               cwd=context.root,
                               stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT,
                               text=True,
                               errors="replace",
                               start_new_session=True)
    try:
        output, _ = process.communicate(timeout=effective_timeout_s)
    except subprocess.TimeoutExpired as error:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        message = f"command timed out after {effective_timeout_s:g} s and was killed"
        if timeout_s is not None and timeout_s > context.command_timeout_s:
            message += (f"; that is the server limit of {context.command_timeout_s:g} s, and a larger timeout_seconds "
                        "cannot raise it. Run a faster command or tell the user")
        raise WorkspaceError(message, f"run_command(command=..., background=true) runs it without the limit, then command_status(process_id=...)") from error
    # the exit code trails the output on its own bracketed line, so it cannot be mistaken for something the command printed
    result = output_utils.truncate_output(output.rstrip("\n"), context.max_output_chars) + f"\n[exit code {process.returncode}]"

    return result
