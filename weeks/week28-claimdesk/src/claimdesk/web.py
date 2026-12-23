"""The demo screen for day 5: a queue, a case page, and an approve form.

Plain HTML from FastAPI, no front-end build: it is a prototype to show the customer.
"""

from __future__ import annotations

from html import escape

from fastapi import FastAPI, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse

from claimdesk.approve import NotAllowed
from claimdesk.desk import Desk

STYLE = (
    "<style>body{font:15px system-ui;margin:2rem;max-width:60rem}"
    "td,th{padding:.3rem .8rem;text-align:left;border-bottom:1px solid #ddd}"
    ".block{color:#a40000}.fraud{color:#8a4b00}.review{color:#555}"
    "pre{background:#f6f6f6;padding:1rem;white-space:pre-wrap}</style>"
)


def page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(
        f"<!doctype html><title>{escape(title)}</title>{STYLE}<h1>{escape(title)}</h1>{body}"
    )


def status(case) -> str:
    if case.decision is None:
        return "open"
    return escape(f"{case.decision.outcome} by {case.decision.handler}")


def create_app(desk: Desk) -> FastAPI:
    app = FastAPI(title="claimdesk prototype")

    @app.get("/")
    def queue() -> HTMLResponse:
        rows = "".join(
            f"<tr><td><a href='/cases/{escape(c.ref)}'>{escape(c.ref)}</a></td>"
            f"<td>{escape(c.claim.policy_id) if c.claim else 'needs keying'}</td>"
            f"<td>{escape(c.route)}</td><td>{c.proposed:,.2f}</td>"
            f"<td>{status(c)}</td></tr>"
            for c in desk.cases.values()
        )
        return page(
            "Glass claims queue",
            "<table><tr><th>Case</th><th>Policy</th><th>Route</th>"
            f"<th>Proposed</th><th>Status</th></tr>{rows}</table>",
        )

    @app.get("/cases/{ref}")
    def case(ref: str) -> HTMLResponse:
        c = desk.cases.get(ref)
        if c is None:
            raise HTTPException(404)
        facts = (
            "".join(f"<li>{k}: {escape(str(v))}</li>" for k, v in vars(c.claim).items())
            if c.claim
            else "".join(f"<li>{escape(p)}</li>" for p in c.problems)
        )
        found = (
            "".join(
                f"<li class='{f.severity}'>{escape(f.severity)}: {escape(f.message)}</li>"
                for f in c.findings
            )
            or "<li>nothing found</li>"
        )
        form = (
            ""
            if c.decision or c.route == "siu"
            else f"<form method='post' action='/cases/{escape(ref)}/decide'>"
            "<p>Handler <input name='handler' required> Outcome <select name='outcome'>"
            "<option>paid</option><option>declined</option></select> Amount "
            f"<input name='amount' value='{c.proposed:.2f}'></p>"
            "<p>Note <input name='note' size='60'></p><button>Decide</button></form>"
        )
        return page(
            f"Case {ref}: {c.route}",
            f"<h2>Extracted</h2><ul>{facts}</ul><h2>Checks</h2><ul>{found}</ul>"
            f"<h2>Proposed payout: {c.proposed:,.2f}</h2>{form}"
            f"<h2>Email</h2><pre>{escape(c.email)}</pre>",
        )

    @app.post("/cases/{ref}/decide")
    def decide(
        ref: str,
        handler: str = Form(...),
        outcome: str = Form("paid"),
        amount: float = Form(...),
        note: str = Form(""),
    ):
        if ref not in desk.cases:
            raise HTTPException(404)
        try:
            desk.decide(ref, handler, outcome=outcome, amount=amount, note=note)
        except NotAllowed as error:
            raise HTTPException(422, str(error)) from error
        return RedirectResponse(f"/cases/{ref}", status_code=303)

    return app
