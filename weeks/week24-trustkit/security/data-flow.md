# P3 data flow (summary for reviewers)

1. A ticket arrives from the help desk with the sender's email, the ticket text and,
   often, a shipment id. It may contain names, phone numbers and addresses.
2. P3 pseudonymises personal data (trustkit.pii) before any model call. The model sees
   tokens such as <EMAIL_1>; the mapping stays in the worker's memory for that ticket.
3. P3 looks up the shipment (shipfast-mcp) and the policies (search_policies).
4. Claude (through Amazon Bedrock in the customer's account, Week 23) classifies the
   ticket and drafts a reply from tokens and facts.
5. Code decides any action (triage.policy). Credits over $250 and all reroutes wait for a
   person.
6. The draft's tokens are replaced with the real values for the human reviewer only.
7. Every decision and approval is written to the audit chain (trustkit.audit) and
   shipped to CloudWatch Logs; logs pass through trustkit.scrub first.

Data at rest: the golden set and policies (no real customer data) in S3 with SSE-KMS;
the audit chain in CloudWatch Logs. No ticket text is stored by P3 after triage.
