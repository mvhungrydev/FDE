"""Policy as tests: what the customer's security team was promised, checked on every push."""

from tests.iac import blocks, module

REQUIRED = {
    "bedrock-mantle",
    "bedrock-runtime",
    "sts",
    "logs",
    "ecr.api",
    "ecr.dkr",
    "secretsmanager",
}


def test_no_way_to_the_internet():
    types = {t for t, _, _ in blocks("customer", "resource")}
    assert "aws_internet_gateway" not in types and "aws_nat_gateway" not in types
    assert "aws_eip" not in types
    for t, name, body in blocks("customer", "resource"):
        if t == "aws_route_table":
            assert not body.get("route"), f"route table {name} has routes"
        if t == "aws_route":
            raise AssertionError(f"extra route {name}")


def test_security_groups_never_open_to_the_world():
    for t, name, body in blocks("customer", "resource"):
        if t != "aws_security_group":
            continue
        for rule in body.get("egress", []) + body.get("ingress", []):
            assert "0.0.0.0/0" not in rule.get("cidr_blocks", []), name
            assert rule["from_port"] == rule["to_port"] == 443, name


def test_interface_endpoints_cover_p3_and_use_private_dns():
    module_ = module("customer")
    services = set(module_["locals"][0]["interface_services"])
    assert services == REQUIRED
    (endpoint,) = [
        b
        for t, n, b in blocks("customer", "resource")
        if t == "aws_vpc_endpoint" and n == "interface"
    ]
    assert endpoint["private_dns_enabled"] is True
    assert endpoint["vpc_endpoint_type"] == "Interface"
    assert "endpoint-bedrock.json" in endpoint["policy"]
    vpc = next(b for t, n, b in blocks("customer", "resource") if t == "aws_vpc")
    assert vpc["enable_dns_support"] is True and vpc["enable_dns_hostnames"] is True


def test_vendor_role_is_bounded_and_uses_the_trust_file():
    role = next(
        b
        for t, n, b in blocks("customer", "resource")
        if t == "aws_iam_role" and n == "vendor_deployer"
    )
    assert "trust-vendor.json" in role["assume_role_policy"]
    assert role["permissions_boundary"] and role["max_session_duration"] == 3600


def test_vendor_side_assumes_with_external_id_and_source_identity():
    (provider,) = module("vendor")["provider"]
    assume = provider["aws"]["assume_role"][0]
    assert assume["external_id"] == "${var.external_id}"
    assert assume["source_identity"] == "${var.operator}"
    sensitive = [
        v for group in module("vendor")["variable"] for k, v in group.items() if k == "external_id"
    ]
    assert sensitive[0]["sensitive"] is True
