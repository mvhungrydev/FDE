"""ShipFast Customer 360: the operations lead's screen.

uv run streamlit run src/c360/ui.py
"""

from __future__ import annotations

import streamlit as st

from c360.config import Settings
from c360.ontology import (  # noqa: F401 - ActionRefused, EscalateShipment: TODO 9
    ActionRefused,
    Actor,
    EscalateShipment,
    Role,
    ShipFast,
)

# Dev sign-in. In production, st.login() with the customer's IdP replaces this
# (see Lesson 2), and roles come from the IdP's groups.
USERS = {
    "maria@shipfast.example": Role.OPS_LEAD,
    "sam@shipfast.example": Role.VIEWER,
}


@st.cache_resource
def get_shipfast(warehouse: str, app_db: str) -> ShipFast:
    return ShipFast(warehouse, app_db)


def sign_in() -> Actor:
    email = st.sidebar.selectbox("Signed in as (dev mode)", list(USERS), key="user")
    actor = Actor(email=email, role=USERS[email])
    st.sidebar.caption(f"Role: **{actor.role.value}**")
    return actor


def customer_page(sf: ShipFast, actor: Actor) -> None:
    text = st.text_input(
        "Find a customer", placeholder="name, CRM id or account number", key="search"
    )
    if not text.strip():
        st.info("Search for a customer to see their shipments, tickets and escalations.")
        return
    matches = sf.search_customers(text.strip())
    if not matches:
        st.warning(f"No customer matches “{text}”.")
        return
    labels = {c.key: f"{c.name} · {c.key} · {c.city}" for c in matches}
    key = st.selectbox("Customer", list(labels), format_func=labels.get, key="customer")
    customer = sf.customer(key)
    summary = sf.summary(key)

    st.header(customer.name)
    ids = [
        f"CRM {customer.crm_id}" if customer.crm_id else "not in CRM",
        f"account {customer.account_no}" if customer.account_no else "no billing account",
        f"tier {customer.tier}" if customer.tier else None,
    ]
    st.caption(" · ".join(i for i in ids if i))
    if customer.source == "billing_only":
        st.warning("Billing knows this customer but the CRM does not. Tell the sales team.")

    cols = st.columns(4)
    cols[0].metric("Shipments, last 90 days", summary.get("shipments_90d", 0))
    rate = summary.get("late_rate_90d")
    cols[1].metric("Late, last 90 days", "–" if rate is None else f"{rate:.0%}")
    cols[2].metric("Open shipments", summary.get("open_shipments", 0))
    cols[3].metric("Open tickets", summary.get("open_tickets", 0))

    open_shipments = sf.shipments_of(customer, open_only=True)
    escalated = {e.shipment_id for e in sf.escalations(customer_key=key, status="open")}
    st.subheader("Open shipments")
    if open_shipments:
        st.dataframe(
            [
                {
                    "shipment": s.id,
                    "status": s.status,
                    "promised": s.promised_date,
                    "late": "⚠ late" if s.is_late else "",
                    "days late": s.days_late,
                    "carrier": s.carrier,
                    "escalated": "yes" if s.id in escalated else "",
                }
                for s in open_shipments
            ],
            hide_index=True,
            width="stretch",
        )
        escalation_form(sf, actor, [s.id for s in open_shipments if s.id not in escalated])
    else:
        st.write("Nothing in transit.")

    st.subheader("Tickets")
    tickets = sf.tickets_of(customer)
    if tickets:
        st.dataframe(
            [
                {
                    "ticket": t.id,
                    "status": t.status,
                    "subject": t.subject,
                    "from": t.requester_email,
                    "matched by": t.match_method,
                    "created": t.created_at,
                }
                for t in tickets[:50]
            ],
            hide_index=True,
            width="stretch",
        )
    else:
        st.write("No tickets traced to this customer.")

    with st.expander("All shipments"):
        st.dataframe(
            [
                {
                    "shipment": s.id,
                    "status": s.status,
                    "created": s.created_at,
                    "promised": s.promised_date,
                    "late": s.is_late,
                }
                for s in sf.shipments_of(customer)
            ],
            hide_index=True,
            width="stretch",
        )


def escalation_form(sf: ShipFast, actor: Actor, candidates: list[str]) -> None:
    if actor.role is not Role.OPS_LEAD:
        st.info("Read-only: ask an ops lead to escalate a shipment.")
        return
    if not candidates:
        st.caption("Every open shipment is already escalated.")
        return
    st.markdown("**Escalate a shipment**")
    shipment_id = st.selectbox("Shipment", candidates, key="esc_shipment")
    priority = st.radio("Priority", ["high", "critical"], horizontal=True, key="esc_priority")
    reason = st.text_area(
        "Why?", key="esc_reason", placeholder="e.g. customer's production line stops Friday"
    )
    if st.button("Escalate", type="primary", key="esc_submit"):
        try:
            escalation = sf.escalate(
                EscalateShipment(shipment_id=shipment_id, priority=priority, reason=reason), actor
            )
        except ActionRefused as exc:
            st.error(f"Not escalated: {exc}")
        else:
            st.success(f"Escalation #{escalation.id} opened for {shipment_id}.")


def escalations_page(sf: ShipFast, actor: Actor) -> None:
    st.subheader("Open escalations")
    rows = [e.model_dump() for e in sf.escalations(status="open")]
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.write("None open.")
    if actor.role is Role.OPS_LEAD:
        st.subheader("Audit log")
        st.dataframe(sf.audit_log(), hide_index=True, width="stretch")


def main() -> None:
    st.set_page_config(page_title="ShipFast Customer 360", layout="wide")
    settings = Settings.from_env()
    if not settings.warehouse.exists():
        st.error(f"No warehouse at {settings.warehouse}. Run the pipeline first.")
        st.stop()
    sf = get_shipfast(str(settings.warehouse), str(settings.app_db))
    actor = sign_in()
    st.title("ShipFast Customer 360")
    page = st.sidebar.radio("Page", ["Customer 360", "Escalations"], key="page")
    if page == "Customer 360":
        customer_page(sf, actor)
    else:
        escalations_page(sf, actor)


main()
