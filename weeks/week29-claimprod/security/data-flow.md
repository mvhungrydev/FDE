# Data flow
Email (insurer's mail system) -> claimdesk in the insurer's AWS account -> Bedrock through a
VPC endpoint -> decision stored in the claims system. No data leaves the account.
