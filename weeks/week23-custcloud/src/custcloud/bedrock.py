"""Claude through Amazon Bedrock, inside the customer's account, with assumed credentials.

Two Bedrock endpoints serve Claude:
- bedrock-mantle: the Claude Messages API at /anthropic/v1/messages (AnthropicBedrockMantle).
  Model ids look like "anthropic.claude-sonnet-5-5".
- bedrock-runtime: InvokeModel (AnthropicBedrock). Newer models need an inference profile
  id: a prefix such as "us." or "global." before the model id.
Both can be reached privately through interface VPC endpoints (PrivateLink).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from anthropic import AnthropicBedrock, AnthropicBedrockMantle  # used in TODO 3 too

from custcloud.credentials import AssumedRole, Creds

Endpoint = Literal["mantle", "runtime"]
MODELS = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"}
GEOS = {"global", "us", "eu", "jp", "au"}


def bedrock_model(model: str, endpoint: Endpoint, geo: str = "us") -> str:
    """The id Bedrock expects for one of our model names."""
    # TODO 2: known models only; mantle: anthropic.<model>; runtime: <geo>.anthropic.<model>
    raise NotImplementedError("TODO 2")


def vpce_base_url(dns_name: str, endpoint: Endpoint) -> str:
    """The base URL for an endpoint-specific DNS name (when private DNS is off).

    The mantle client adds /v1/messages to its base URL, and its default base URL ends in
    /anthropic. Pass a bare VPC endpoint host and the path loses /anthropic."""
    host = dns_name.removeprefix("https://").rstrip("/")
    return f"https://{host}/anthropic" if endpoint == "mantle" else f"https://{host}"


@dataclass
class ClaudeFactory:
    """Hands out a Bedrock client signed with the role's current credentials, and builds a
    new one when the role's credentials change. (The SDK client keeps the keys it was
    given, so a client built at 9:00 would fail at 10:00.)"""

    role: AssumedRole
    region: str
    endpoint: Endpoint = "mantle"
    base_url: str | None = None
    client_options: dict[str, Any] = field(default_factory=dict)
    _client: Any = field(default=None, init=False)
    _for: Creds | None = field(default=None, init=False)

    def client(self) -> AnthropicBedrock | AnthropicBedrockMantle:
        # TODO 3: rebuild only when the role hands back different credentials
        raise NotImplementedError("TODO 3")
