import json
from concurrent.futures import ThreadPoolExecutor

from docex.batch import SharedLedger, run_folder
from docex.extract import extract
from tests.fakeapi import LABELS, FakeClaude, oracle

DOCS = LABELS.parent / "docs"


def test_a_folder_with_workers(tmp_path):
    fake = FakeClaude(responder=oracle)
    client, ledger = fake.client(), SharedLedger()

    def one(path):
        if path.name == "claim-06.txt":
            raise RuntimeError("disk on fire")
        return extract(client, ledger, path, path.name.split("-")[0])

    results = run_folder(sorted(DOCS.glob("*.txt")), one, tmp_path, workers=4)
    statuses = {r.doc: r.status for r in results}
    assert len(results) == 14 and statuses["claim-06.txt"] == "failed"
    assert statuses["bol-06.txt"] == statuses["claim-05.txt"] == "review"
    lines = (tmp_path / "results.jsonl").read_text().splitlines()
    assert json.loads(lines[0])["doc"] == "bol-01.txt"
    review = (tmp_path / "review.csv").read_text()
    assert "bol-06.txt" in review and "disk on fire" in review and "bol-01.txt" not in review
    assert sum(r["calls"] for r in ledger.summary()) == len(fake.requests)


def test_shared_ledger_works_across_threads(tmp_path):
    ledger = SharedLedger(tmp_path / "ledger.sqlite")
    usage = {"input_tokens": 10, "output_tokens": 1}
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: ledger.record("claude-haiku-5-5", usage, "t", 0.1), range(40)))
    assert ledger.summary()[0]["calls"] == 40
