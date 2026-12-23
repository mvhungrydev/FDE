import boto3
import pytest
from botocore.stub import Stubber

from p4ops.rollback import Rollback, RollbackError, revision_of

ARN = "arn:aws:ecs:us-east-1:222222222222:task-definition/p3-triage:{}"
SVC = {"cluster": "p3", "services": ["p3-triage"]}


def clients():
    kw = {"region_name": "us-east-1", "aws_access_key_id": "a", "aws_secret_access_key": "b"}
    ecs, ssm = boto3.client("ecs", **kw), boto3.client("ssm", **kw)
    return ecs, ssm, Stubber(ecs), Stubber(ssm)


def service(task_def, deployments=None):
    deployments = deployments or [
        {"status": "PRIMARY", "taskDefinition": task_def, "runningCount": 2, "desiredCount": 2}
    ]
    return {
        "services": [
            {"serviceName": "p3-triage", "taskDefinition": task_def, "deployments": deployments}
        ]
    }


def listing(*numbers):
    return {"taskDefinitionArns": [ARN.format(n) for n in numbers]}


def test_revision_of():
    assert revision_of(ARN.format(42)) == ("p3-triage", 42)


def test_target_prefers_known_good():
    ecs, ssm, e, s = clients()
    e.add_response("describe_services", service(ARN.format(44)), SVC)
    s.add_response(
        "get_parameter",
        {"Parameter": {"Name": "/p3/kg", "Value": ARN.format(41)}},
        {"Name": "/p3/kg"},
    )
    with e, s:
        assert Rollback(ecs, ssm, "p3", "p3-triage", "/p3/kg").target() == ARN.format(41)


def test_target_skips_a_known_good_that_is_current():
    ecs, ssm, e, s = clients()
    e.add_response("describe_services", service(ARN.format(44)), SVC)
    s.add_response(
        "get_parameter",
        {"Parameter": {"Name": "/p3/kg", "Value": ARN.format(44)}},
        {"Name": "/p3/kg"},
    )
    e.add_response(
        "list_task_definitions",
        listing(45, 44, 43, 40),
        {"familyPrefix": "p3-triage", "sort": "DESC", "status": "ACTIVE"},
    )
    with e, s:
        r = Rollback(ecs, ssm, "p3", "p3-triage", "/p3/kg")
        assert r.target() == ARN.format(43)  # not 45: newer than current
        assert "known-good revision is the current one" in r.log[0]


def test_no_older_revision_is_an_error():
    ecs, ssm, e, s = clients()
    e.add_response("describe_services", service(ARN.format(1)), SVC)
    e.add_response(
        "list_task_definitions",
        listing(1),
        {"familyPrefix": "p3-triage", "sort": "DESC", "status": "ACTIVE"},
    )
    with e, pytest.raises(RollbackError, match="older than 1"):
        Rollback(ecs, ssm, "p3", "p3-triage").target()


def rolling(e, target, steps):
    e.add_response("describe_services", service(ARN.format(44)), SVC)
    e.add_response(
        "list_task_definitions",
        listing(44, 43),
        {"familyPrefix": "p3-triage", "sort": "DESC", "status": "ACTIVE"},
    )
    e.add_response(
        "update_service",
        {"service": {"serviceName": "p3-triage"}},
        {
            "cluster": "p3",
            "service": "p3-triage",
            "taskDefinition": target,
            "forceNewDeployment": True,
        },
    )
    for deployments in steps:
        e.add_response("describe_services", service(target, deployments), SVC)


def test_run_waits_for_a_steady_deployment():
    ecs, ssm, e, _ = clients()
    target = ARN.format(43)
    old = {
        "status": "ACTIVE",
        "taskDefinition": ARN.format(44),
        "runningCount": 2,
        "desiredCount": 2,
    }
    rolling(
        e,
        target,
        [
            [
                {
                    "status": "PRIMARY",
                    "taskDefinition": target,
                    "runningCount": 0,
                    "desiredCount": 2,
                },
                old,
            ],
            [
                {
                    "status": "PRIMARY",
                    "taskDefinition": target,
                    "runningCount": 2,
                    "desiredCount": 2,
                },
                old,
            ],  # both still running
            [{"status": "PRIMARY", "taskDefinition": target, "runningCount": 2, "desiredCount": 2}],
        ],
    )
    slept = []
    with e:
        r = Rollback(ecs, ssm, "p3", "p3-triage", sleep=slept.append)
        assert r.run("bad release", "mike") == target
    assert slept == [15, 15]
    assert r.log[0] == f"mike: rolling p3-triage back to {target} (bad release)"
    assert r.log[-1] == f"steady on {target} after 30s"
    e.assert_no_pending_responses()


def test_run_gives_up_with_a_clear_message():
    ecs, ssm, e, _ = clients()
    target = ARN.format(43)
    stuck = [{"status": "PRIMARY", "taskDefinition": target, "runningCount": 0, "desiredCount": 2}]
    rolling(e, target, [stuck] * 3)
    with e, pytest.raises(RollbackError, match="not steady after 30s"):
        Rollback(ecs, ssm, "p3", "p3-triage", sleep=lambda s: None).run(
            "x", "mike", timeout_s=30, poll_s=15
        )
