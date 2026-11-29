import os
import signal
import subprocess
import threading
import time

from models.background_command_handles import RunningCommand
from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError
from services import shell_service
from utils import output_utils

MAX_RUNNING_COMMANDS = 5
STOP_GRACE_S = 3


def _collect_output(running: RunningCommand) -> None:
    for line in running.process.stdout:
        running.output_lines.append(line.rstrip("\n"))


def _find_command(context: ServerContext,
                  process_id: str) -> RunningCommand:
    running = context.background_commands.commands.get(str(process_id))
    if running is None:
        known_ids = ", ".join(context.background_commands.commands) or "none"
        raise WorkspaceError(f"no background command with id '{process_id}'; known ids: {known_ids}",
                             "use the id that run_command(background=true) returned")

    return running


def _send_signal_to_group(running: RunningCommand,
                  signal_number: int) -> None:
    try:
        os.killpg(running.process.pid, signal_number)
    except ProcessLookupError:
        # the group already exited between the poll and the signal, which is the outcome the caller wanted
        pass


def start_background_command(context: ServerContext,
                             command: str) -> str:
    """Start a command in the background under the same guard as run_command, and return its id."""

    handles = context.background_commands
    running_count = sum(1 for running in handles.commands.values() if running.process.poll() is None)
    if running_count >= MAX_RUNNING_COMMANDS:
        raise WorkspaceError(f"{running_count} background commands are already running (the limit)",
                             "stop_command(process_id=...) one you no longer need, or wait with command_status(process_id=..., wait_seconds=30)")
    arguments = shell_service.build_guarded_arguments(context, command)
    process = subprocess.Popen(arguments,
                               cwd=context.root,
                               stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT,
                               text=True,
                               errors="replace",
                               start_new_session=True)
    running = RunningCommand(command=command, process=process)
    running.reader_thread = threading.Thread(target=_collect_output, args=(running,), daemon=True)
    running.reader_thread.start()
    process_id = str(handles.next_id)
    handles.commands[process_id] = running
    handles.next_id += 1

    return f"started in the background (id {process_id}); check it with command_status(process_id='{process_id}')"


def read_command_status(context: ServerContext,
                        process_id: str,
                        wait_seconds: float) -> str:
    """Report whether a background command is running or finished, with its newest output; optionally wait for it first."""

    running = _find_command(context, process_id)
    if wait_seconds > 0:
        try:
            running.process.wait(timeout=min(wait_seconds, context.command_timeout_s))
        except subprocess.TimeoutExpired:
            # still running after the wait: the status below reports exactly that
            pass
    return_code = running.process.poll()
    if return_code is not None and running.reader_thread is not None:
        running.reader_thread.join(timeout=2)
    output = output_utils.truncate_output("\n".join(running.output_lines), context.max_output_chars)
    if return_code is None:
        return f"id {process_id} is still running: {running.command}\n{output}"
    how_it_ended = "stopped by stop_command, " if running.was_stopped else ""

    return f"id {process_id} finished ({how_it_ended}{running.command})\n{output}\n[exit code {return_code}]"


def stop_command(context: ServerContext,
                 process_id: str) -> str:
    """Stop a background command and every process it started: TERM first, KILL after a short grace period."""

    running = _find_command(context, process_id)
    if running.process.poll() is not None:
        return f"id {process_id} had already finished [exit code {running.process.returncode}]"
    running.was_stopped = True
    _send_signal_to_group(running, signal.SIGTERM)
    deadline = time.monotonic() + STOP_GRACE_S
    while running.process.poll() is None and time.monotonic() < deadline:
        try:
            running.process.wait(timeout=0.1)
        except subprocess.TimeoutExpired:
            # not stopped yet; the loop re-checks until the grace period ends, then KILL follows
            pass
    if running.process.poll() is None:
        _send_signal_to_group(running, signal.SIGKILL)
        running.process.wait()

    return f"stopped id {process_id} [exit code {running.process.returncode}]"


def stop_all_commands(context: ServerContext) -> None:
    """Stop every background command still running; called when the server exits."""

    for process_id, running in list(context.background_commands.commands.items()):
        if running.process.poll() is None:
            stop_command(context, process_id)
