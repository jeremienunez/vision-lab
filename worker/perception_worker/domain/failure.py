"""Readable failure messages persisted with failed jobs."""


def readable_error(error: Exception) -> str:
    """PostgreSQL rejects failed jobs without a message, so fall back to the error type."""
    return str(error).strip() or type(error).__name__
