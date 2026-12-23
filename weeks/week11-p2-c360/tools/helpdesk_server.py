"""Run the mock helpdesk API:  uv run uvicorn tools.helpdesk_server:app --port 8070

Set HELPDESK_FAIL_RATE=0.2 to make one call in five answer 503 (relay retries them).
"""

import os

from c360.config import REPO, Settings
from c360.helpdesk import TicketStore, create_app

app = create_app(
    TicketStore.from_file(REPO / "data" / "tickets.json"),
    Settings.from_env().helpdesk_key,
    fail_rate=float(os.environ.get("HELPDESK_FAIL_RATE", "0")),
)
