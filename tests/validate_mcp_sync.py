#!/usr/bin/env python3
"""Validate synchronization and required schema fields between .well-known/mcp.json and .well-known/mcp/server-card.json."""
from __future__ import annotations

import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parent.parent
MCP_JSON_PATH = REPO_ROOT / "static" / ".well-known" / "mcp.json"
SERVER_CARD_PATH = REPO_ROOT / "static" / ".well-known" / "mcp" / "server-card.json"

REQUIRED_KEYS = (
    "$schema",
    "protocolVersion",
    "serverInfo",
    "capabilities",
    "authentication",
    "endpoints",
    "content_clusters",
    "author",
    "discovery",
)

SYNCED_TOP_KEYS = (
    "protocolVersion",
    "capabilities",
    "authentication",
    "endpoints",
    "content_clusters",
    "author",
    "last_updated",
)

SYNCED_SERVER_INFO_KEYS = ("title", "description", "version")


def load_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Missing MCP metadata file: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return data


def main() -> int:
    errors: list[str] = []

    try:
        mcp_data = load_json(MCP_JSON_PATH)
        card_data = load_json(SERVER_CARD_PATH)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    for label, doc in (("mcp.json", mcp_data), ("mcp/server-card.json", card_data)):
        for key in REQUIRED_KEYS:
            if key not in doc:
                errors.append(f"{label} missing required top-level key: {key}")

    for key in SYNCED_TOP_KEYS:
        if mcp_data.get(key) != card_data.get(key):
            errors.append(
                f"Drift on '{key}': mcp.json={mcp_data.get(key)!r} != server-card.json={card_data.get(key)!r}"
            )

    mcp_info = mcp_data.get("serverInfo", {})
    card_info = card_data.get("serverInfo", {})
    for subkey in SYNCED_SERVER_INFO_KEYS:
        if mcp_info.get(subkey) != card_info.get(subkey):
            errors.append(
                f"Drift on 'serverInfo.{subkey}': mcp.json={mcp_info.get(subkey)!r} != server-card.json={card_info.get(subkey)!r}"
            )

    if card_data.get("protocolVersion") != "2026-07-28":
        errors.append(
            f"server-card.json protocolVersion must be '2026-07-28', got {card_data.get('protocolVersion')!r}"
        )

    transport = card_data.get("transport", {})
    if transport.get("type") != "streamable-http":
        errors.append(f"server-card.json transport.type must be 'streamable-http', got {transport.get('type')!r}")
    if transport.get("url") != "https://tanhdev.com/mcp":
        errors.append(f"server-card.json transport.url must be 'https://tanhdev.com/mcp', got {transport.get('url')!r}")

    if errors:
        print("MCP synchronization validation FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("MCP synchronization validation PASSED (mcp.json <-> mcp/server-card.json 100% in sync).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
