from dataclasses import dataclass


@dataclass(frozen=True)
class ScriptResult:
    """One run of a vault script. The exit code is part of the contract: tags.py answers in codes, not only in text."""

    exit_code: int                      # 0 done; each script documents what its non-zero codes mean
    stdout: str                         # already stripped of a trailing newline
    stderr: str                         # the script's own refusal message, which usually names the next command
