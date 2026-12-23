"""Typed settings, loaded from a TOML file and validated by Pydantic."""

import tomllib  # noqa: F401
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator  # noqa: F401

from csvprof.checks import BadDateCheck, Check, DuplicateKeyCheck, NullRateCheck  # noqa: F401
from csvprof.models import Severity  # noqa: F401


class Config(BaseModel):
    """Settings for `csvprof check`.

    TODO (Stage 4):
      - model_config: reject unknown keys (extra="forbid") and make it
        immutable (frozen=True)
      - max_null_pct: float, default 20.0, must be between 0 and 100
      - key: str | None, default None. A validator strips it, and turns a
        blank string into None.
      - fail_on: Severity, default Severity.ERROR
    """


def load_config(path: Path | None) -> Config:
    """Read a TOML file into a Config, or return the defaults when path is None.

    TODO (Stage 4): open the file in binary mode ("rb"), parse it with
    tomllib.load, and validate the result with Config.model_validate.
    """
    raise NotImplementedError


def build_checks(config: Config) -> list[Check]:
    """Turn settings into the list of checks to run.

    TODO (Stage 4): always NullRateCheck (with the configured limit) then
    BadDateCheck; add DuplicateKeyCheck only when a key is set.
    """
    raise NotImplementedError
