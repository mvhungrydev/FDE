"""Run a folder of documents with a few workers; write results and a review queue.

Model calls spend their time waiting on the network, so threads help: 4 workers is
about 4 times faster, up to your rate limit. Week 12's Ledger was written for one
thread (SQLite connections refuse to be shared), so this module adds a shared one.
"""

from __future__ import annotations

import csv
import json
import sqlite3
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed  # noqa: F401 - TODO 8
from functools import partial
from pathlib import Path
from typing import Any
from unittest import mock

from llmdesk.costs import Ledger

from docex.extract import Extraction


class SharedLedger(Ledger):
    """Week 12's Ledger, safe to use from several threads.

    Two workers can both pass the budget check before either records its cost, so the
    budget can be overshot by at most (workers - 1) worst-case calls. For a hard cap,
    reserve the worst case inside the lock before calling, and settle up afterwards.
    """

    def __init__(self, path: str | Path = ":memory:", daily_budget: float = 2.00) -> None:
        shared = partial(sqlite3.connect, check_same_thread=False)
        with mock.patch("llmdesk.costs.sqlite3.connect", shared):
            super().__init__(path, daily_budget)
        self.lock = threading.Lock()

    def check(self, estimate: float) -> None:
        with self.lock:
            super().check(estimate)

    def record(self, *args: Any, **kwargs: Any) -> float:
        with self.lock:
            return super().record(*args, **kwargs)


def run_folder(
    paths: list[Path], extract_one: Callable[[Path], Extraction], out: Path, *, workers: int = 4
) -> list[Extraction]:
    """Extract every path; write results.jsonl and review.csv into `out`."""
    out.mkdir(parents=True, exist_ok=True)
    results: list[Extraction] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(extract_one, path): path for path in paths}
        for future in as_completed(futures):
            path = futures[future]
            try:
                results.append(future.result())
            except Exception as exc:  # noqa: BLE001 - recorded, not swallowed
                results.append(
                    Extraction(
                        doc=path.name,
                        kind="?",
                        status="failed",
                        reasons=[f"{type(exc).__name__}: {exc}"],
                    )
                )
    results.sort(key=lambda r: r.doc)
    with (out / "results.jsonl").open("w", encoding="utf-8") as handle:
        for r in results:
            handle.write(
                json.dumps(
                    {
                        "doc": r.doc,
                        "kind": r.kind,
                        "status": r.status,
                        "data": r.data(),
                        "reasons": r.reasons,
                        "attempts": r.attempts,
                        "models": r.models,
                        "cost": round(r.cost, 6),
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    with (out / "review.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["doc", "kind", "status", "reasons"])
        for r in results:
            if r.status != "ok":
                writer.writerow([r.doc, r.kind, r.status, " | ".join(r.reasons)])
    return results
