import logging
from pathlib import Path

from trustkit.scrub import ScrubFilter, scan_tree, scrub

FAKE_KEY = "sk-ant-api03-" + "x" * 40  # built at runtime: not a literal
FAKE_AWS = "AKIA" + "ABCDEFGHIJKLMNOP"


def test_scrub_secrets_and_pii():
    text = f"key={FAKE_KEY} id={FAKE_AWS} mail=dana@shipfast.example"
    assert scrub(text) == "key=[anthropic_key] id=[aws_access_key] mail=[email]"


def test_log_records_leave_clean(caplog):
    logger = logging.getLogger("p3.test")
    handler = logging.StreamHandler()
    caplog.handler.addFilter(ScrubFilter())
    logger.addHandler(handler)
    with caplog.at_level(logging.INFO, logger="p3.test"):
        logger.info("calling with key %s for %s", FAKE_KEY, "mia@example.com")
        try:
            raise RuntimeError(f"auth failed for {FAKE_KEY}")
        except RuntimeError:
            logger.exception("boom")
    logger.removeHandler(handler)
    text = caplog.text
    assert FAKE_KEY not in text and "mia@example.com" not in text
    assert "[anthropic_key]" in text and "[email]" in text
    assert "RuntimeError" in text  # the traceback survives, scrubbed


def test_scan_finds_committed_secrets(tmp_path: Path):
    (tmp_path / "app.py").write_text(f'API_KEY = "{FAKE_KEY}"\nok = 1\n')
    (tmp_path / "conf").mkdir()
    (tmp_path / "conf" / "aws.ini").write_text(f"aws_access_key_id = {FAKE_AWS}\n")
    (tmp_path / "tests.py").write_text(f'FAKE = "{FAKE_KEY}"  # trustkit: allow\n')
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "lib.py").write_text(f"{FAKE_KEY}\n")
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\xff\xfe" + b"\x00" * 50)
    (tmp_path / "id_rsa").write_text("-----BEGIN RSA PRIVATE KEY-----\nabc\n")  # trustkit: allow
    leaks = [(leak.path, leak.line, leak.kind) for leak in scan_tree(tmp_path)]
    assert leaks == [
        ("app.py", 1, "anthropic_key"),
        ("conf/aws.ini", 1, "aws_access_key"),
        ("id_rsa", 1, "private_key"),
    ]


def test_this_repository_has_no_secrets():
    root = Path(__file__).resolve().parents[1]
    assert scan_tree(root) == []
