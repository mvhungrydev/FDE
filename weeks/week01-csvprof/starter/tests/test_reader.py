"""Tests for csvprof.reader. Run with: uv run pytest tests/test_reader.py"""

from pathlib import Path

import pytest

from csvprof.reader import detect_delimiter, detect_encoding, read_rows


def write_bytes(tmp_path: Path, raw: bytes) -> Path:
    path = tmp_path / "input.csv"
    path.write_bytes(raw)
    return path


# --- Stage 2: detect_encoding -------------------------------------------------


def test_encoding_plain_utf8():
    assert detect_encoding("name\nZoë\n".encode()) == "utf-8-sig"


def test_encoding_utf8_with_bom():
    assert detect_encoding("\ufeffname\n".encode()) == "utf-8-sig"


def test_encoding_windows_excel_export():
    assert detect_encoding("name\nJosé\n".encode("cp1252")) == "cp1252"


def test_encoding_last_resort_never_fails():
    # 0x81 is undefined in cp1252 and invalid as a UTF-8 start byte.
    assert detect_encoding(b"name\n\x81\n") == "latin-1"


# --- Stage 2: detect_delimiter ------------------------------------------------


@pytest.mark.parametrize(
    ("sample", "expected"),
    [
        ("a,b,c\n1,2,3\n", ","),
        ("a;b;c\n1;2;3\n", ";"),
        ("a\tb\tc\n1\t2\t3\n", "\t"),
        ("a|b|c\n1|2|3\n", "|"),
    ],
)
def test_delimiter_detected(sample, expected):
    assert detect_delimiter(sample) == expected


def test_delimiter_falls_back_to_comma():
    assert detect_delimiter("just one column\nno delimiters here\n") == ","


# --- Stage 3: read_rows -------------------------------------------------------


def test_read_rows_strips_bom_from_first_header(tmp_path):
    headers, _ = read_rows(write_bytes(tmp_path, "\ufeffid,name\n1,Ana\n".encode()))
    assert headers == ["id", "name"]


def test_read_rows_strips_whitespace(tmp_path):
    headers, rows = read_rows(write_bytes(tmp_path, b" id , name \n 1 ,  Ana \n"))
    assert headers == ["id", "name"]
    assert rows == [{"id": "1", "name": "Ana"}]


def test_read_rows_skips_blank_lines(tmp_path):
    _, rows = read_rows(write_bytes(tmp_path, b"id,name\n1,Ana\n\n,\n2,Ben\n"))
    assert [row["id"] for row in rows] == ["1", "2"]


def test_read_rows_pads_short_rows(tmp_path):
    _, rows = read_rows(write_bytes(tmp_path, b"id,name,city\n1,Ana\n"))
    assert rows == [{"id": "1", "name": "Ana", "city": ""}]


def test_read_rows_keeps_quoted_commas(tmp_path):
    _, rows = read_rows(write_bytes(tmp_path, b'id,company\n1,"Acme, Inc."\n'))
    assert rows[0]["company"] == "Acme, Inc."


def test_read_rows_windows_semicolon_export(tmp_path):
    raw = "id;name\n1;José\n".encode("cp1252")
    headers, rows = read_rows(write_bytes(tmp_path, raw))
    assert headers == ["id", "name"]
    assert rows[0]["name"] == "José"
