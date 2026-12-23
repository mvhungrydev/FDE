"""Tests for csvprof.config. Run with: uv run pytest tests/test_config.py"""

import pytest
from pydantic import ValidationError

from csvprof.checks import BadDateCheck, DuplicateKeyCheck, NullRateCheck
from csvprof.config import Config, build_checks, load_config
from csvprof.models import Severity

# --- Stage 4: the Config model -----------------------------------------------


def test_defaults():
    config = Config()
    assert config.max_null_pct == 20.0
    assert config.key is None
    assert config.fail_on is Severity.ERROR


def test_strings_are_converted_to_the_right_types():
    config = Config.model_validate({"max_null_pct": "35", "fail_on": "warning"})
    assert config.max_null_pct == 35.0
    assert config.fail_on is Severity.WARNING


@pytest.mark.parametrize("value", [-1, 100.5, "lots"])
def test_null_limit_must_be_a_percentage(value):
    with pytest.raises(ValidationError):
        Config(max_null_pct=value)


def test_unknown_keys_are_rejected():
    with pytest.raises(ValidationError) as caught:
        Config.model_validate({"max_nul_pct": 5})  # typo
    assert "max_nul_pct" in str(caught.value)


def test_unknown_severity_is_rejected():
    with pytest.raises(ValidationError):
        Config.model_validate({"fail_on": "fatal"})


@pytest.mark.parametrize("value", ["", "   "])
def test_blank_key_means_no_key(value):
    assert Config(key=value).key is None


def test_key_is_stripped():
    assert Config(key=" customer_id ").key == "customer_id"


def test_config_is_frozen():
    with pytest.raises(ValidationError):
        Config().max_null_pct = 50


# --- Stage 4: loading and building --------------------------------------------


def test_load_config_none_gives_defaults():
    assert load_config(None) == Config()


def test_load_config_reads_toml(tmp_path):
    path = tmp_path / "csvprof.toml"
    path.write_text('max_null_pct = 25\nkey = "customer_id"\nfail_on = "warning"\n')
    config = load_config(path)
    assert config == Config(max_null_pct=25, key="customer_id", fail_on=Severity.WARNING)


def test_build_checks_without_key():
    checks = build_checks(Config(max_null_pct=30))
    assert checks == [NullRateCheck(max_null_pct=30), BadDateCheck()]


def test_build_checks_with_key():
    checks = build_checks(Config(key="customer_id"))
    assert DuplicateKeyCheck(key="customer_id") in checks
