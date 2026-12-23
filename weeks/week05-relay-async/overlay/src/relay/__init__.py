"""relay: a small, well-tested client for unreliable HTTP APIs."""

from relay.aio import AsyncApiClient
from relay.auth import ClientCredentials
from relay.client import ApiClient
from relay.errors import AuthError, PermanentError, RelayError, TransientError
from relay.jobs import Outcome, run_all
from relay.ratelimit import TokenBucket
from relay.retry import RetryPolicy

__all__ = [
    "ApiClient",
    "AsyncApiClient",
    "AuthError",
    "ClientCredentials",
    "Outcome",
    "PermanentError",
    "RelayError",
    "RetryPolicy",
    "TokenBucket",
    "TransientError",
    "run_all",
]
