"""claimdesk demo  |  claimdesk serve [--claude]"""

from __future__ import annotations

import argparse
from pathlib import Path

from claimdesk.claims_api import FileClaimsAPI
from claimdesk.desk import Desk
from claimdesk.extract import RegexModel
from claimdesk.policy import PolicyStore


def build(data: Path, use_claude: bool = False) -> Desk:
    if use_claude:  # pragma: no cover - needs credentials
        import anthropic

        from claimdesk.extract import ClaudeModel

        model = ClaudeModel(anthropic.Anthropic())
    else:
        model = RegexModel()
    desk = Desk(
        model, PolicyStore.from_csv(data / "policies.csv"), FileClaimsAPI(data / "claims_api.json")
    )
    for path in sorted((data / "inbox").glob("*.txt")):
        desk.receive(path.stem, path.read_text())
    return desk


def main() -> None:
    parser = argparse.ArgumentParser(prog="claimdesk")
    parser.add_argument("command", choices=["demo", "serve"])
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--claude", action="store_true")
    args = parser.parse_args()
    desk = build(args.data, args.claude)
    if args.command == "demo":
        for case in desk.cases.values():
            print(
                f"{case.ref:10} {case.route:15} {case.proposed:9,.2f}  "
                + "; ".join(f.code for f in case.findings)
            )
    else:  # pragma: no cover
        import uvicorn

        from claimdesk.web import create_app

        uvicorn.run(create_app(desk), host="127.0.0.1", port=8000)
