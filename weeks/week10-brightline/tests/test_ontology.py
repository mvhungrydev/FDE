import pydantic
import pytest

from brightline.ontology import (
    ActionError,
    Asset,
    AssignTechnician,
    CloseWorkOrder,
    CreateWorkOrder,
    Customer,
    Priority,
    Site,
    Status,
    Technician,
    WorkOrder,
    load_sample,
)


@pytest.fixture
def ont():
    return load_sample()


def pick(ont, *, matching: bool):
    """An open order plus a technician who is (or is not) right for it."""
    for order in ont.all(WorkOrder):
        asset = ont.get(Asset, order.asset_id)
        region = ont.site_of(order).region
        for tech in ont.all(Technician):
            ok = asset.kind in tech.skills and tech.region == region
            if ok == matching:
                return order, tech
    raise AssertionError("sample data has no such pair")


def test_sample_loads_and_links_resolve(ont):
    customer = ont.get(Customer, "CUST-001")
    sites = ont.linked(customer, "sites")
    assert sites and all(isinstance(s, Site) for s in sites)
    asset = next(iter(ont.all(Asset)))
    assert ont.owner(asset, "assets").id == asset.site_id


def test_links_check_direction(ont):
    with pytest.raises(TypeError):
        ont.linked(next(iter(ont.all(Site))), "sites")


def test_objects_are_immutable(ont):
    order = next(iter(ont.all(WorkOrder)))
    with pytest.raises(pydantic.ValidationError):
        order.status = Status.CLOSED


def test_assign_then_close_is_audited(ont):
    order, tech = pick(ont, matching=True)
    ont.apply(AssignTechnician(work_order_id=order.id, technician_id=tech.id), actor="dana")
    closed = ont.apply(
        CloseWorkOrder(work_order_id=order.id, resolution="Replaced the condenser fan motor"),
        actor="lee",
    )
    assert closed.status is Status.CLOSED and closed.technician_id == tech.id
    assert [(e.action, e.actor) for e in ont.audit] == [
        ("assign_technician", "dana"),
        ("close_work_order", "lee"),
    ]
    assert ont.audit[0].params == {"work_order_id": order.id, "technician_id": tech.id}


def test_wrong_technician_is_refused_and_nothing_changes(ont):
    order, tech = pick(ont, matching=False)
    with pytest.raises(ActionError):
        ont.apply(AssignTechnician(work_order_id=order.id, technician_id=tech.id), actor="dana")
    assert ont.get(WorkOrder, order.id).status is Status.OPEN
    assert ont.audit == []


def test_skill_and_region_rules_both_apply(ont):
    order, _ = pick(ont, matching=True)
    asset = ont.get(Asset, order.asset_id)
    region = ont.site_of(order).region
    other_region = next(r for r in ["Dallas", "Fort Worth", "Plano"] if r != region)
    wrong_skill = next(k for k in ["hvac", "elevator", "fire"] if k != asset.kind)
    ont.sync(Technician(id="T-AWAY", name="Away", region=other_region, skills={asset.kind}))
    ont.sync(Technician(id="T-SKILL", name="Skill", region=region, skills={wrong_skill}))
    with pytest.raises(ActionError, match="works in"):
        ont.apply(AssignTechnician(work_order_id=order.id, technician_id="T-AWAY"), actor="d")
    with pytest.raises(ActionError, match="skill"):
        ont.apply(AssignTechnician(work_order_id=order.id, technician_id="T-SKILL"), actor="d")


def test_cannot_assign_twice_or_close_unassigned(ont):
    order, tech = pick(ont, matching=True)
    with pytest.raises(ActionError, match="assigned"):
        ont.apply(CloseWorkOrder(work_order_id=order.id, resolution="Fixed it properly"), actor="d")
    ont.apply(AssignTechnician(work_order_id=order.id, technician_id=tech.id), actor="d")
    with pytest.raises(ActionError, match="not open"):
        ont.apply(AssignTechnician(work_order_id=order.id, technician_id=tech.id), actor="d")


def test_close_needs_a_real_resolution(ont):
    order, tech = pick(ont, matching=True)
    ont.apply(AssignTechnician(work_order_id=order.id, technician_id=tech.id), actor="d")
    with pytest.raises(ActionError, match="resolution"):
        ont.apply(CloseWorkOrder(work_order_id=order.id, resolution="done"), actor="d")


def test_unknown_ids_are_action_errors(ont):
    with pytest.raises(ActionError, match="not found"):
        ont.apply(AssignTechnician(work_order_id="WO-99999", technician_id="TECH-01"), actor="d")


def test_create_work_order(ont):
    asset = next(iter(ont.all(Asset)))
    order = ont.apply(
        CreateWorkOrder(
            asset_id=asset.id, priority=Priority.URGENT, summary="  Alarm panel beeping  "
        ),
        actor="dana",
    )
    assert order.id == "WO-00061" and order.summary == "Alarm panel beeping"
    assert order in ont.linked(asset, "work_orders")
