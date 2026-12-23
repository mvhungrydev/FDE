# The vendor side: your CI deploys into the customer's account by assuming their role.
terraform {
  required_version = ">= 1.8"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

variable "customer_role_arn" {
  type = string
}

variable "external_id" {
  type      = string
  sensitive = true
}

variable "operator" {
  description = "Who is deploying, e.g. mike@shipfast.example (recorded as SourceIdentity)"
  type        = string
}

provider "aws" {
  alias  = "customer"
  region = "us-east-1"
  assume_role {
    role_arn        = var.customer_role_arn
    external_id     = var.external_id
    session_name    = "p3-deploy"
    source_identity = var.operator
  }
}

# Everything created with provider = aws.customer lands in the customer's account.
data "aws_caller_identity" "customer" {
  provider = aws.customer
}

output "deploying_as" {
  value = data.aws_caller_identity.customer.arn
}
