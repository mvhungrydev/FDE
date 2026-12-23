"""Blocking and matching quality on the sample accounts.

Run: uv run python tools/er_report.py
"""

from brightline import er
from brightline.sample import make_accounts

crm, billing, truth = make_accounts()
left = [er.Record.from_raw(r["crm_id"], r) for r in crm]
right = [er.Record.from_raw(r["billing_id"], r) for r in billing]

pairs = er.candidate_pairs(left, right)
print(
    f"records: {len(left)} CRM x {len(right)} billing = {len(left) * len(right):,} possible pairs"
)
print(
    f"blocking: {len(pairs):,} candidates, pair completeness {len(pairs & truth) / len(truth):.1%}"
)

decision = er.resolve(left, right)
scores = er.evaluate(set(decision.matches.items()), truth)
print(
    f"matching at {er.MATCH_AT}: precision {scores['precision']:.3f}, "
    f"recall {scores['recall']:.3f}, f1 {scores['f1']:.3f}"
)
print(f"review queue: {len(decision.review)} pairs")
by_left = {r.id: r for r in left}
by_right = {r.id: r for r in right}
for a, b, value in decision.review[:5]:
    left_rec, right_rec = by_left[a], by_right[b]
    print(
        f"  {value:.3f}  {left_rec.name!r} {left_rec.zip}  <->  {right_rec.name!r} {right_rec.zip}"
    )
