"""Public data errors. I/O and network errors keep their native types."""


class ArchiveError(ValueError):
    """The selected archive violates the generated format."""


class MissingEntryError(ArchiveError):
    """The requested number has no valid literal entry."""
