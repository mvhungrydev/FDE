import json

from trustkit.audit import AuditChain


def chain(tmp_path, n=4):
    log = AuditChain(tmp_path / "audit.jsonl", b"k" * 32)
    for i in range(n):
        log.append("dana", "approve", ticket=f"P3-{i:04d}", amount=100 + i)
    return log


def lines(log):
    return log.path.read_text().splitlines()


def write(log, rows):
    log.path.write_text("\n".join(rows) + "\n")


def test_an_untouched_chain_verifies(tmp_path):
    log = chain(tmp_path)
    assert log.verify() == [] and log.verify(expected_head=log.last_mac()) == []
    assert [json.loads(x)["seq"] for x in lines(log)] == [1, 2, 3, 4]


def test_every_kind_of_tampering_is_caught(tmp_path):
    log = chain(tmp_path)
    original = lines(log)
    head = log.last_mac()

    edited = json.loads(original[1])
    edited["details"]["amount"] = 9999  # change a value
    write(log, [original[0], json.dumps(edited, sort_keys=True), *original[2:]])
    assert log.verify() == ["line 2: contents changed (MAC mismatch)"]

    write(log, [original[0], *original[2:]])  # delete a line
    assert "line 2: does not follow the previous entry" in log.verify()

    write(log, [original[1], original[0], *original[2:]])  # reorder
    assert any("does not follow" in p for p in log.verify())

    write(log, original[:3])  # cut off the newest line
    assert log.verify() == []  # the chain alone cannot tell...
    assert log.verify(expected_head=head) == [
        "the log ends before the last published head (truncated?)"
    ]  # ...the head can


def test_a_forger_without_the_key_cannot_rebuild_the_chain(tmp_path):
    log = chain(tmp_path)
    forged = AuditChain(tmp_path / "forged.jsonl", b"wrong-key" * 4)
    for row in lines(log):
        entry = json.loads(row)
        forged.append(entry["actor"], entry["action"], **entry["details"])
    real_key = AuditChain(forged.path, b"k" * 32)
    assert len(real_key.verify()) == 4  # every line fails with the real key
