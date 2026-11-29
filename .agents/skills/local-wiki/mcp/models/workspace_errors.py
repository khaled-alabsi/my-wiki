class WorkspaceError(Exception):
    """A tool call the workspace refused. The message, and its fix line when there is one, is shown to the model."""

    def __init__(self,
                 message: str,
                 fix: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.fix = fix

    def __str__(self) -> str:
        if self.fix is None:
            return self.message
        return f"{self.message}\n  fix: {self.fix}"
