"""One service, three integrations: CRM webhooks in, SSO users in, ontology actions out."""

import json
from collections.abc import Mapping, Sequence
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel

from brightline.oidc import OidcConfig, TokenError, roles_from_claims, verify_token
from brightline.ontology import (
    ActionError,
    AssignTechnician,
    Customer,
    NotFound,
    Ontology,
    Status,
    WorkOrder,
)
from brightline.webhooks import Inbox, SignatureError, verify

SIGNATURE_HEADER = "Brightline-Signature"


class User(BaseModel):
    sub: str
    email: str
    roles: set[str]


class AssignBody(BaseModel):
    technician_id: str


def crm_handler(ontology: Ontology):
    """What each CRM event means for the ontology. Unknown types are ignored on purpose."""

    def handle(event: dict[str, Any]) -> None:
        if event["type"] in {"customer.created", "customer.updated"}:
            data = event["data"]
            ontology.sync(Customer(id=data["id"], name=data["name"]))

    return handle


def create_app(
    *,
    webhook_secrets: Sequence[bytes],
    inbox: Inbox,
    ontology: Ontology,
    keys: Mapping[str, Any],
    oidc: OidcConfig,
    role_map: Mapping[str, str],
) -> FastAPI:
    app = FastAPI(title="brightline")

    @app.post("/webhooks/crm")
    async def crm_webhook(request: Request) -> dict[str, bool]:
        body = await request.body()  # the RAW bytes: re-serialised JSON would not verify
        try:
            verify(webhook_secrets, request.headers.get(SIGNATURE_HEADER, ""), body)
        except SignatureError as exc:
            raise HTTPException(401, f"invalid signature: {exc}") from None
        try:
            fresh = inbox.accept(json.loads(body))
        except (ValueError, AttributeError) as exc:
            raise HTTPException(400, f"bad event: {exc}") from None
        return {"accepted": True, "duplicate": not fresh}

    def current_user(authorization: Annotated[str, Header()] = "") -> User:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise HTTPException(
                401, "bearer token required", headers={"WWW-Authenticate": "Bearer"}
            )
        try:
            claims = verify_token(token, keys, oidc)
        except TokenError as exc:
            raise HTTPException(401, str(exc), headers={"WWW-Authenticate": "Bearer"}) from None
        return User(
            sub=claims["sub"],
            email=claims.get("email", ""),
            roles=roles_from_claims(claims, role_map),
        )

    CurrentUser = Annotated[User, Depends(current_user)]

    @app.get("/me")
    def me(user: CurrentUser) -> User:
        return user

    @app.get("/work-orders/open")
    def open_orders(user: CurrentUser, region: str | None = None) -> list[WorkOrder]:
        orders = [o for o in ontology.all(WorkOrder) if o.status is Status.OPEN]
        if region:
            orders = [o for o in orders if ontology.site_of(o).region == region]
        return orders

    @app.post("/work-orders/{work_order_id}/assign")
    def assign(work_order_id: str, body: AssignBody, user: CurrentUser) -> WorkOrder:
        if "dispatcher" not in user.roles:
            raise HTTPException(403, "dispatcher role required")
        action = AssignTechnician(work_order_id=work_order_id, technician_id=body.technician_id)
        try:
            ontology.get(WorkOrder, work_order_id)
            return ontology.apply(action, actor=user.email or user.sub)  # type: ignore[return-value]
        except NotFound as exc:
            raise HTTPException(404, f"not found: {exc.args[0]}") from None
        except ActionError as exc:
            raise HTTPException(409, str(exc)) from None

    return app
