data "aws_caller_identity" "current" {}

# The role the vendor (you) assumes to deploy and operate P3. It trusts one role in the
# vendor account, only with the ExternalId, and records who acted (SourceIdentity).
resource "aws_iam_role" "vendor_deployer" {
  name                 = "ShipFastP3Deployer"
  max_session_duration = 3600
  assume_role_policy = templatefile("${path.module}/../../policies/trust-vendor.json", {
    vendor_account_id = var.vendor_account_id
    external_id       = var.external_id
  })
  permissions_boundary = aws_iam_policy.boundary.arn
}

# A permissions boundary caps whatever is attached to the deploy role later.
resource "aws_iam_policy" "boundary" {
  name = "ShipFastP3Boundary"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["ecs:*", "ecr:*", "logs:*", "secretsmanager:GetSecretValue", "iam:PassRole"]
      Resource = "*"
      Condition = { StringEquals = { "aws:RequestedRegion" = var.region } }
    }]
  })
}

# The app's own role: Claude through Bedrock, its data bucket, nothing else.
resource "aws_iam_role" "app" {
  name = "ShipFastP3App"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = { StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id } }
    }]
  })
}

resource "aws_iam_role_policy" "app" {
  name = "p3-app"
  role = aws_iam_role.app.id
  policy = templatefile("${path.module}/../../policies/app-bedrock.json", {
    mantle_model_arns = jsonencode(var.mantle_model_arns)
    data_bucket       = var.data_bucket
  })
}

output "vendor_role_arn" {
  value = aws_iam_role.vendor_deployer.arn
}
