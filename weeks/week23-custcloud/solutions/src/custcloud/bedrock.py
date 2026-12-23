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
    if model not in MODELS:
        raise ValueError(f"unknown model {model!r}")
    if endpoint == "mantle":
        return f"anthropic.{model}"
    if geo not in GEOS:
        raise ValueError(f"unknown inference profile prefix {geo!r}")
    return f"{geo}.anthropic.{model}"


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
        creds = self.role.get()
        if self._client is None or creds != self._for:
            cls = AnthropicBedrockMantle if self.endpoint == "mantle" else AnthropicBedrock
            self._client = cls(
                aws_access_key=creds.access_key,
                aws_secret_key=creds.secret_key,
                aws_session_token=creds.session_token,
                aws_region=self.region,
                base_url=self.base_url,
                **self.client_options,
            )
            self._for = creds
        return self._client
