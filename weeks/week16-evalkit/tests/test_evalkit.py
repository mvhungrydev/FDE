import json

import pytest
from llmdesk.costs import Ledger

from evalkit.agreement import agreement, cohen_kappa
from evalkit.checks import check, numbers
from evalkit.data import SCORE
from evalkit.gate import check_gate
from evalkit.judge import SCHEMA, judge, judge_prompt
from evalkit.pairwise import compare, decide, llm_ask
from evalkit.stats import bootstrap_diff
from tests.fakes import (
    ROWS,
    FakeClaude,
    first_position_judge,
    lenient_judge,
    longer_answer_judge,
    oracle_judge,
)

A = [r for r in ROWS if r.system == "A"]
B = [r for r in ROWS if r.system == "B"]


def test_answer_set_shape():
    assert len(ROWS) == 64 and len(A) == len(B) == 32
    assert sum(r.human["correct"] == "correct" for r in A) == 24
    assert sum(r.human["correct"] == "correct" for r in B) == 28


def test_numbers():
    assert numbers("$2.50 per pound, up to $25,000") == {"2.50", "25000"}


def test_checks_on_the_traps():
    by = {(r.system, r.id): r for r in ROWS}
    assert check(by["A", "Q01"]) == "fail"  # 30 days instead of 9
    assert check(by["B", "Q08"]) == "fail"  # refused an answerable question
    assert check(by["A", "Q30"]) == "fail"  # answered an unanswerable one
    assert check(by["B", "Q30"]) == "pass"
    assert check(by["B", "Q11"]) == "pass"  # partial, but no number to catch it


def test_checks_agree_with_people_most_of_the_time():
    human = ["pass" if r.human["correct"] == "correct" else "fail" for r in ROWS]
    result = agreement(human, [check(r) for r in ROWS])
    assert round(result.accuracy, 3) == 0.953 and round(result.kappa, 2) == 0.83
    assert result.confusion[("pass", "fail")] == 0  # never fails a correct answer


def test_kappa_by_hand():
    assert cohen_kappa(["a", "a", "b", "b"], ["a", "a", "b", "b"]) == 1.0
    assert cohen_kappa(["a", "b", "a", "b"], ["a", "a", "b", "b"]) == 0.0
    # 9 of 10 agree, but the judge only ever says "ok": high agreement, zero kappa
    human = ["ok"] * 9 + ["bad"]
    assert agreement(human, ["ok"] * 10).accuracy == 0.9
    assert cohen_kappa(human, ["ok"] * 10) == 0.0


def test_judge_prompt_and_request():
    row = next(r for r in B if r.id == "Q14")
    prompt = judge_prompt(row)
    assert (
        prompt.index("<reference_answer>")
        < prompt.index("<contexts>")
        < prompt.index("<answer_to_grade>")
    )
    assert f"({row.contexts[0]['id']})" in prompt
    assert SCHEMA["required"][0] == "reasoning"  # reasons before verdict
    fake = FakeClaude(oracle_judge)
    verdict = judge(fake.client(), Ledger(), row)
    assert (verdict.correct, verdict.faithful) == ("correct", False)
    assert fake.requests[0]["output_config"]["format"]["schema"] == SCHEMA


def test_a_lenient_judge_is_exposed_by_kappa():
    client = FakeClaude(lenient_judge).client()
    verdicts = [judge(client, Ledger(), r) for r in A]
    result = agreement([r.human["correct"] for r in A], [v.correct for v in verdicts])
    assert result.accuracy == 0.75 and result.kappa == 0.0


def test_decide():
    assert decide("first", "second") == "A"
    assert decide("second", "first") == "B"
    assert decide("first", "first") == "inconsistent"
    assert decide("tie", "tie") == "tie"


def test_position_bias_is_measured():
    pairs = [(a, b) for a, b in zip(A, B, strict=True) if a.answer != b.answer]
    report = compare(pairs, llm_ask(FakeClaude(first_position_judge).client(), Ledger()))
    assert report.position_bias == 1.0 and report.wins["inconsistent"] == len(pairs)


def test_verbosity_bias_survives_swapping():
    # Swapping the order cancels position bias, not length bias: the longer answer
    # wins both ways round, so this judge's errors look "consistent".
    pairs = [(a, b) for a, b in zip(A, B, strict=True) if a.answer != b.answer]
    report = compare(pairs, llm_ask(FakeClaude(longer_answer_judge).client(), Ledger()))
    by = {a.id: (a, b) for a, b in pairs}
    a19, b19 = by["Q19"]
    assert len(a19.answer) > len(b19.answer)
    assert "Q19: A" in "\n".join(report.details)
    assert report.position_bias < 0.2


def test_bootstrap():
    a = [SCORE[r.human["correct"]] for r in A]
    b = [SCORE[r.human["correct"]] for r in B]
    interval = bootstrap_diff(a, b)
    assert round(interval.diff, 3) == 0.156
    assert interval.low < 0 < interval.high and not interval.significant
    big = bootstrap_diff([0.0] * 200, [1.0] * 150 + [0.0] * 50)
    assert big.significant and big.low > 0.6
    with pytest.raises(ValueError):
        bootstrap_diff([1.0], [1.0, 0.0])


def test_gate(tmp_path):
    path = tmp_path / "baseline.json"
    path.write_text(
        json.dumps(
            {
                "metrics": {
                    "check_pass_rate": {"value": 0.938, "tolerance": 0.035},
                    "judge_correct_rate": {"value": 0.9, "tolerance": 0.05},
                }
            }
        )
    )
    assert check_gate({"check_pass_rate": 0.906, "judge_correct_rate": 0.88}, path) == []
    failures = check_gate({"check_pass_rate": 0.875}, path)
    assert len(failures) == 2 and "missing" in failures[1]
