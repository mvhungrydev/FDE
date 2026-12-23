# Week 23: custcloud — P3 inside the customer's AWS account

The pieces that let P3 run in a second AWS account that plays the customer: an assumed
role with an ExternalId, Claude through Amazon Bedrock over PrivateLink, a VPC with no way
to the internet, IAM policy checks, and a preflight that proves all of it from inside.

## Setup

```bash
uv sync
uv run pytest -q          # starter: 13 failed, 11 passed
```

No AWS account is needed for the tests: STS is stubbed with botocore's Stubber, Bedrock
requests are captured before they leave, and the Terraform is read as data.

## Your TODOs

| TODO | File | What |
|---|---|---|
| 1 | `credentials.py` `AssumedRole.get` | assume once, refresh before expiry |
| 2 | `bedrock.py` `bedrock_model` | the model ids each Bedrock endpoint expects |
| 3 | `bedrock.py` `ClaudeFactory.client` | rebuild the client when credentials change |
| 4 | `preflight.py` `check_private_dns` | Bedrock resolves to private addresses only |
| 5 | `preflight.py` `check_no_egress` | the internet is unreachable |
| 6 | `policies.py` `lint_trust` | no cross-account trust without an ExternalId |

`solutions/` mirrors `src/`.

## Terraform

- `terraform/customer/`: the customer account: private-only VPC, interface endpoints with
  private DNS, the vendor deploy role (ExternalId, SourceIdentity, permissions boundary),
  and the app role. Policies live in `policies/*.json` so `custcloud.policies` can lint
  them and the tests can check them.
- `terraform/vendor/`: your side, deploying into the customer account by assuming the role.

The Terraform was parsed and checked by the tests here but never planned or applied (no
Terraform or AWS access in the author's environment). `terraform validate`, `plan` and
`apply` against your two accounts are part of the week.
