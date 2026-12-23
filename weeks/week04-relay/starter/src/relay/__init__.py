"""relay: a small, well-tested client for unreliable HTTP APIs."""

from relay.auth import ClientCredentials
from relay.client import ApiClient
from relay.errors import AuthError, PermanentError, RelayError, TransientError
from relay.retry import RetryPolicy

__all__ = [
    "ApiClient",
    "AuthError",
    "ClientCredentials",
    "PermanentError",
    "RelayError",
    "RetryPolicy",
    "TransientError",
]
