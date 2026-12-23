"""Who is who across systems.

1. CRM customer <-> ops billing account: fuzzy, scored, one-to-one (as in Week 10),
   with the email domain as the strongest signal.
2. Ticket -> CRM customer: exact contact email, else the company's email domain,
   else the shipment the ticket mentions, else unknown.

Results go to the `resolved` schema; dbt reads them as sources.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

import duckdb
from rapidfuzz import fuzz

FREEMAIL = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "aol.com"}
LEGAL = {"llc", "inc", "incorporated", "co", "company", "corp", "corporation", "group", "grp"}
MATCH_AT = 0.60


def norm_name(name: str) -> str:
    text = re.sub(r"[^a-z0-9 ]+", " ", name.lower().replace(".", "").replace("&", " and "))
    return " ".join(w for w in text.split() if w not in LEGAL)


def company_domain(email: str | None) -> str:
    """'ap@MesaTile.com' -> 'mesatile.com'; personal mailboxes -> ''."""
    if not email or "@" not in email:
        return ""
    domain = email.rsplit("@", 1)[1].strip().lower()
    return "" if domain in FREEMAIL else domain


@dataclass(frozen=True)
class Party:
    id: str
    name: str
    domain: str
    city: str


def keys(p: Party) -> set[str]:
    out = {f"city:{p.city}:{p.name[:4]}"}
    if p.domain:
        out.add(f"domain:{p.domain}")
    words = p.name.split()
    if len(words) >= 2:
        out.add(f"name:{words[0]}:{words[1][:3]}")
    return out


def score(a: Party, b: Party) -> float:
    name = fuzz.token_sort_ratio(a.name, b.name) / 100
    domain = 1.0 if a.domain and a.domain == b.domain else 0.0
    city = 1.0 if a.city == b.city else 0.0
    return 0.45 * name + 0.40 * domain + 0.15 * city


def match_accounts(crm: list[Party], accounts: list[Party]) -> list[tuple[str, str, float]]:
    """Return (crm_id, account_no, score), one-to-one, best first."""
    index: dict[str, list[Party]] = defaultdict(list)
    for account in accounts:
        for key in keys(account):
            index[key].append(account)
    scored: dict[tuple[str, str], float] = {}
    for customer in crm:
        for key in keys(customer):
            for account in index.get(key, ()):
                pair = (customer.id, account.id)
                if pair not in scored:
                    scored[pair] = score(customer, account)
    matches, used_crm, used_acc = [], set(), set()
    for (crm_id, account_no), value in sorted(scored.items(), key=lambda kv: (-kv[1], kv[0])):
        if value < MATCH_AT:
            break
        if crm_id in used_crm or account_no in used_acc:
            continue
        matches.append((crm_id, account_no, round(value, 3)))
        used_crm.add(crm_id)
        used_acc.add(account_no)
    return matches


def link_tickets(
    tickets: list[dict],
    contacts: dict[str, str],  # contact email (lowercase) -> crm_id
    domains: dict[str, str],  # company domain -> crm_id (only unambiguous ones)
    shipment_owner: dict[str, str],  # shipment_id -> crm_id
) -> list[tuple[str, str | None, str]]:
    """Return (ticket_id, crm_id or None, method) for every ticket."""
    out = []
    for ticket in tickets:
        email = (ticket["requester_email"] or "").strip().lower()
        if email in contacts:
            out.append((ticket["ticket_id"], contacts[email], "contact_email"))
        elif company_domain(email) in domains:
            out.append((ticket["ticket_id"], domains[company_domain(email)], "email_domain"))
        elif ticket.get("shipment_id") in shipment_owner:
            out.append((ticket["ticket_id"], shipment_owner[ticket["shipment_id"]], "shipment"))
        else:
            out.append((ticket["ticket_id"], None, "unmatched"))
    return out


def run(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Read raw tables, resolve, and replace the `resolved` tables. Returns counts."""
    crm_rows = con.execute(
        "SELECT crm_id, company, contact_email, city FROM raw.crm_customers"
    ).fetchall()
    acc_rows = con.execute(
        "SELECT account_no, account_name, billing_email, city FROM raw.accounts"
    ).fetchall()
    crm = [Party(i, norm_name(n), company_domain(e), c) for i, n, e, c in crm_rows]
    accounts = [Party(i, norm_name(n), company_domain(e), c) for i, n, e, c in acc_rows]
    account_links = match_accounts(crm, accounts)

    contacts = {e.strip().lower(): i for i, _, e, _ in crm_rows if e}
    by_domain: dict[str, set[str]] = defaultdict(set)
    for party in crm:
        if party.domain:
            by_domain[party.domain].add(party.id)
    domains = {d: next(iter(ids)) for d, ids in by_domain.items() if len(ids) == 1}
    crm_of_account = {acc: crm_id for crm_id, acc, _ in account_links}
    shipment_owner = {
        sid: crm_of_account[acc]
        for sid, acc in con.execute("SELECT shipment_id, account_no FROM raw.shipments").fetchall()
        if acc in crm_of_account
    }
    ticket_rows = con.execute(
        "SELECT ticket_id, requester_email, shipment_id FROM raw.tickets"
    ).fetchall()
    tickets = [{"ticket_id": t, "requester_email": e, "shipment_id": s} for t, e, s in ticket_rows]
    ticket_links = link_tickets(tickets, contacts, domains, shipment_owner)

    con.execute("CREATE SCHEMA IF NOT EXISTS resolved")
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute(
            "CREATE OR REPLACE TABLE resolved.customer_links "
            "(crm_id VARCHAR, account_no VARCHAR, score DOUBLE)"
        )
        if account_links:
            con.executemany("INSERT INTO resolved.customer_links VALUES (?, ?, ?)", account_links)
        con.execute(
            "CREATE OR REPLACE TABLE resolved.ticket_links "
            "(ticket_id VARCHAR, crm_id VARCHAR, method VARCHAR)"
        )
        if ticket_links:
            con.executemany("INSERT INTO resolved.ticket_links VALUES (?, ?, ?)", ticket_links)
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return {
        "customer_links": len(account_links),
        "ticket_links": len(ticket_links),
        "tickets_unmatched": sum(1 for _, c, _ in ticket_links if c is None),
    }
