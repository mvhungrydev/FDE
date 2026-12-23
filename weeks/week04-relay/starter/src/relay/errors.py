"""What can go wrong, as a small family of exceptions callers can catch."""


class RelayError(Exception):
    """Base class: catch this to handle every relay failure in one place."""

    def __init__(self, message: str, *, status: int | None = None, url: str | None = None):
        super().__init__(message)
        self.status = status
        self.url = url


class TransientError(RelayError):
    """A failure that might succeed later (timeouts, 429, 5xx), after retries ran out."""


class PermanentError(RelayError):
    """A failure that retrying won't fix (400, 403, 404, malformed pagination)."""


class AuthError(RelayError):
    """Credentials were rejected, even after fetching a fresh token."""
