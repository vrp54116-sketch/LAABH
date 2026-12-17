"""Exceptions raised by the LAABH catalogue loader and interface."""


class CatalogueError(Exception):
    """Base error for catalogue operations."""


class UnsafePathError(CatalogueError):
    """Raised when a path escapes or attempts to escape the runtime boundary."""


class CatalogueLoadError(CatalogueError):
    """Raised when a required runtime directory or file cannot be loaded."""


class CatalogueValidationError(CatalogueError):
    """Raised when runtime data fails structural, integrity, or mode checks."""


class RecordNotFoundError(CatalogueError, KeyError):
    """Raised when a requested record ID does not exist in the loaded catalogue."""
