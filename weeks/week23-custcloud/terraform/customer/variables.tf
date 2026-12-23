variable "region" {
  type    = string
  default = "us-east-1"
}

variable "vendor_account_id" {
  description = "ShipFast's (the vendor's) AWS account, allowed to assume the deploy role"
  type        = string
}

variable "external_id" {
  description = "Chosen by the customer and shared with the vendor out of band"
  type        = string
  sensitive   = true
}

variable "vpc_cidr" {
  type    = string
  default = "10.42.0.0/16"
}

variable "mantle_model_arns" {
  description = "ARNs the app may call through bedrock-mantle. Take the format from the AWS docs for bedrock-mantle:CreateInference; never use *."
  type        = list(string)
}

variable "data_bucket" {
  type = string
}
