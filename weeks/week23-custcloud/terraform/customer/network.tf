# A VPC with private subnets only: no internet gateway, no NAT. AWS services are reached
# through VPC endpoints (PrivateLink), which is the only way out.

data "aws_availability_zones" "available" {
  state = "available"
}

resource "aws_vpc" "p3" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true # both are needed for private DNS on interface endpoints
  enable_dns_hostnames = true
  tags                 = { Name = "p3" }
}

resource "aws_subnet" "private" {
  count             = 2
  vpc_id            = aws_vpc.p3.id
  cidr_block        = cidrsubnet(var.vpc_cidr, 8, count.index)
  availability_zone = data.aws_availability_zones.available.names[count.index]
  tags              = { Name = "p3-private-${count.index}" }
}

resource "aws_route_table" "private" {
  vpc_id = aws_vpc.p3.id
  tags   = { Name = "p3-private" } # no routes added: only the VPC's own local route
}

resource "aws_route_table_association" "private" {
  count          = 2
  subnet_id      = aws_subnet.private[count.index].id
  route_table_id = aws_route_table.private.id
}

resource "aws_security_group" "app" {
  name   = "p3-app"
  vpc_id = aws_vpc.p3.id

  egress {
    description     = "HTTPS to the VPC endpoints only"
    from_port       = 443
    to_port         = 443
    protocol        = "tcp"
    security_groups = [aws_security_group.endpoints.id]
  }

  egress {
    description     = "HTTPS to S3 through the gateway endpoint"
    from_port       = 443
    to_port         = 443
    protocol        = "tcp"
    prefix_list_ids = [aws_vpc_endpoint.s3.prefix_list_id]
  }
}

resource "aws_security_group" "endpoints" {
  name   = "p3-endpoints"
  vpc_id = aws_vpc.p3.id

  ingress {
    description = "HTTPS from the VPC"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = [var.vpc_cidr]
  }
}

locals {
  # Interface endpoints P3 needs: Claude, credentials, logs, images, secrets.
  interface_services = ["bedrock-mantle", "bedrock-runtime", "sts", "logs", "ecr.api",
  "ecr.dkr", "secretsmanager"]
}

resource "aws_vpc_endpoint" "interface" {
  for_each            = toset(local.interface_services)
  vpc_id              = aws_vpc.p3.id
  service_name        = "com.amazonaws.${var.region}.${each.value}"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = aws_subnet.private[*].id
  security_group_ids  = [aws_security_group.endpoints.id]
  private_dns_enabled = true
  policy = each.value == "bedrock-mantle" ? templatefile("${path.module}/../../policies/endpoint-bedrock.json", {
    mantle_model_arns = jsonencode(var.mantle_model_arns)
    account_id        = data.aws_caller_identity.current.account_id
  }) : null
}

resource "aws_vpc_endpoint" "s3" {
  vpc_id            = aws_vpc.p3.id
  service_name      = "com.amazonaws.${var.region}.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [aws_route_table.private.id]
}
