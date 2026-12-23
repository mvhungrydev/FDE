"""Typed settings, loaded from a TOML file and validated by Pydantic."""

import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator

from csvprof.checks import BadDateCheck, Check, DuplicateKeyCheck, NullRateCheck
from csvprof.models import Severity


class Config(BaseModel):
    """Settings for `csvprof check`. Unknown keys are rejected, so typos fail loudly."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    max_null_pct: float = Field(default=20.0, ge=0, le=100)
    key: str | None = None
    fail_on: Severity = Severity.ERROR

    @field_validator("key")
    @classmethod
    def blank_key_means_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


def load_config(path: Path | None) -> Config:
    """Read a TOML file into a Config, or return the defaults when path is None."""
    if path is None:
        return Config()
    with path.open("rb") as file:
        return Config.model_validate(tomllib.load(file))


def build_checks(config: Config) -> list[Check]:
    """Turn settings into the list of checks to run."""
    checks: list[Check] = [NullRateCheck(max_null_pct=config.max_null_pct), BadDateCheck()]
    if config.key:
        checks.append(DuplicateKeyCheck(key=config.key))
    return checks
