"""Brightline's ontology: the objects, links and actions operators actually think in.

Objects are immutable. Two ways change them, and only two:
- sync():    source systems (CRM, CDC replica) publish their latest version of a record.
- apply():   a person or agent runs an Action. Actions check rules first and are audited.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict


class Skill(StrEnum):
    HVAC = "hvac"
    ELEVATOR = "elevator"
    FIRE = "fire"


class Priority(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    URGENT = "urgent"


class Status(StrEnum):
    OPEN = "open"
    ASSIGNED = "assigned"
    CLOSED = "closed"


class OntologyObject(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    id: str


class Customer(OntologyObject):
    name: str


class Site(OntologyObject):
    customer_id: str
    name: str
    region: str


class Asset(OntologyObject):
    site_id: str
    kind: Skill
    installed: date


class Technician(OntologyObject):
    name: str
    region: str
    skills: frozenset[Skill]


class WorkOrder(OntologyObject):
    asset_id: str
    priority: Priority
    summary: str
    status: Status = Status.OPEN
    technician_id: str | None = None
    resolution: str | None = None


@dataclass(frozen=True)
class Link:
    """One-to-many: each `many` object points at its `one` through `foreign_key`."""

    name: str
    one: type[OntologyObject]
    many: type[OntologyObject]
    foreign_key: str


LINKS = {
    link.name: link
    for link in [
        Link("sites", Customer, Site, "customer_id"),
        Link("assets", Site, Asset, "site_id"),
        Link("work_orders", Asset, WorkOrder, "asset_id"),
        Link("assigned_work", Technician, WorkOrder, "technician_id"),
    ]
}


class NotFound(KeyError):
    pass


class ActionError(Exception):
    """A rule said no. Nothing was changed."""


@dataclass(frozen=True)
class AuditEntry:
    at: datetime
    actor: str
    action: str
    params: dict[str, Any]
    object_id: str


class Ontology:
    def __init__(self) -> None:
        self._objects: dict[type[OntologyObject], dict[str, OntologyObject]] = {}
        self.audit: list[AuditEntry] = []

    # --- reading -------------------------------------------------------------
    def get[T: OntologyObject](self, kind: type[T], object_id: str) -> T:
        try:
            return self._objects[kind][object_id]  # type: ignore[return-value]
        except KeyError:
            raise NotFound(f"{kind.__name__} {object_id}") from None

    def all[T: OntologyObject](self, kind: type[T]) -> Iterator[T]:
        yield from self._objects.get(kind, {}).values()  # type: ignore[misc]

    def linked(self, obj: OntologyObject, link_name: str) -> list[OntologyObject]:
        """Follow a link forward: customer -> its sites."""
        link = LINKS[link_name]
        if not isinstance(obj, link.one):
            raise TypeError(f"{link_name} starts from {link.one.__name__}")
        return [o for o in self.all(link.many) if getattr(o, link.foreign_key) == obj.id]

    def owner(self, obj: OntologyObject, link_name: str) -> OntologyObject | None:
        """Follow a link backward: site -> its customer."""
        link = LINKS[link_name]
        if not isinstance(obj, link.many):
            raise TypeError(f"{link_name} ends at {link.many.__name__}")
        key = getattr(obj, link.foreign_key)
        return None if key is None else self.get(link.one, key)

    def site_of(self, work_order: WorkOrder) -> Site:
        asset = self.owner(work_order, "work_orders")
        return self.owner(asset, "assets")  # type: ignore[arg-type,return-value]

    # --- writing ---------------------------------------------------------------
    def sync(self, obj: OntologyObject) -> None:
        """A source system's latest version of a record. Not an Action: no rules, no audit."""
        self._objects.setdefault(type(obj), {})[obj.id] = obj

    def apply(self, action: Action, actor: str) -> OntologyObject:
        action.check(self)  # raises ActionError and changes nothing
        result = action.edit(self)
        self._objects.setdefault(type(result), {})[result.id] = result
        self.audit.append(
            AuditEntry(
                datetime.now(UTC), actor, action.name, action.model_dump(mode="json"), result.id
            )
        )
        return result

    def next_id(self, kind: type[OntologyObject], prefix: str, width: int = 5) -> str:
        return f"{prefix}-{len(self._objects.get(kind, {})) + 1:0{width}d}"


class Action(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    name: ClassVar[str]

    def check(self, ontology: Ontology) -> None:
        """Raise ActionError if this action must not run."""

    def edit(self, ontology: Ontology) -> OntologyObject:
        raise NotImplementedError


class CreateWorkOrder(Action):
    name: ClassVar[str] = "create_work_order"
    asset_id: str
    priority: Priority
    summary: str

    def check(self, ontology: Ontology) -> None:
        try:
            ontology.get(Asset, self.asset_id)
        except NotFound:
            raise ActionError(f"no asset {self.asset_id}") from None
        if not self.summary.strip():
            raise ActionError("summary is empty")

    def edit(self, ontology: Ontology) -> WorkOrder:
        return WorkOrder(
            id=ontology.next_id(WorkOrder, "WO"),
            asset_id=self.asset_id,
            priority=self.priority,
            summary=self.summary.strip(),
        )


class AssignTechnician(Action):
    name: ClassVar[str] = "assign_technician"
    work_order_id: str
    technician_id: str

    def check(self, ontology: Ontology) -> None:
        try:
            order = ontology.get(WorkOrder, self.work_order_id)
            tech = ontology.get(Technician, self.technician_id)
        except NotFound as exc:
            raise ActionError(f"not found: {exc.args[0]}") from None
        if order.status is not Status.OPEN:
            raise ActionError(f"{order.id} is {order.status}, not open")
        asset = ontology.get(Asset, order.asset_id)
        if asset.kind not in tech.skills:
            raise ActionError(f"{tech.id} has no {asset.kind} skill")
        site = ontology.site_of(order)
        if site.region != tech.region:
            raise ActionError(f"{tech.id} works in {tech.region}, the site is in {site.region}")

    def edit(self, ontology: Ontology) -> WorkOrder:
        order = ontology.get(WorkOrder, self.work_order_id)
        return order.model_copy(
            update={"status": Status.ASSIGNED, "technician_id": self.technician_id}
        )


class CloseWorkOrder(Action):
    name: ClassVar[str] = "close_work_order"
    work_order_id: str
    resolution: str

    def check(self, ontology: Ontology) -> None:
        try:
            order = ontology.get(WorkOrder, self.work_order_id)
        except NotFound as exc:
            raise ActionError(f"not found: {exc.args[0]}") from None
        if order.status is not Status.ASSIGNED:
            raise ActionError(f"{order.id} is {order.status}; only assigned orders can close")
        if len(self.resolution.strip()) < 10:
            raise ActionError("resolution must say what was done (10+ characters)")

    def edit(self, ontology: Ontology) -> WorkOrder:
        order = ontology.get(WorkOrder, self.work_order_id)
        return order.model_copy(
            update={"status": Status.CLOSED, "resolution": self.resolution.strip()}
        )


def load_sample(seed: int = 10) -> Ontology:
    from brightline.sample import make_field_ops

    data = make_field_ops(seed)
    ontology = Ontology()
    for kind, key in [
        (Customer, "customers"),
        (Site, "sites"),
        (Asset, "assets"),
        (Technician, "technicians"),
        (WorkOrder, "work_orders"),
    ]:
        for record in data[key]:
            ontology.sync(kind.model_validate(record))
    return ontology
