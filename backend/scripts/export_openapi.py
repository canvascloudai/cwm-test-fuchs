"""Write the OpenAPI document to backend/openapi.json (contract for the frontend client).

CI regenerates it and fails on drift (API_DESIGN.md §5)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from adpilot.core.security.jwt import JwtVerifier
from adpilot.main_api import create_app


def main() -> None:
    app = create_app(verifier=JwtVerifier(issuer="https://unused", audience="unused", jwks={"keys": []}))
    out = Path(__file__).resolve().parents[1] / "openapi.json"
    text = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
    if "--check" in sys.argv:
        if not out.exists() or out.read_text() != text:
            sys.exit("openapi.json is out of date: run `uv run python scripts/export_openapi.py`")
        return
    out.write_text(text)


if __name__ == "__main__":
    main()
