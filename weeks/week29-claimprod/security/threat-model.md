# Threat model (claimdesk v1)

| Threat | Where | Control |
|---|---|---|
| An email tells the model to set the amount to $9,999 or mark it fast track | extraction | the model only returns fields; amount is checked against the invoice by a handler on anything over $1,000; routes are computed in code, never by the model |
| An email tells the model to reveal its instructions | extraction | the prompt holds nothing secret; the reply is a tool call with fixed fields |
| A forged invoice | checks | VIN and policy checks; repeat-claim check against the claims system; SIU route |
| A handler pays without reading | decision | every decision is recorded with a name; amounts changed need a note; weekly sample review |
