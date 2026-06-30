#!/usr/bin/env python3
"""Analyst Agent — runs real SQL queries, confirms log access is denied."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from sdk.client import AIToolClient, MCPError

GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://ai-tool-gateway.ai-system.svc.cluster.local")


def _text(result: dict) -> str:
    if result and result.get("content"):
        return result["content"][0].get("text", "")
    return ""


def _denied(result: dict) -> bool:
    return bool(result and result.get("isError"))


def main():
    client = AIToolClient(GATEWAY_URL, "analyst-agent")

    print("=== Analyst Agent (MCP JSON-RPC 2.0) ===")

    info = client.initialize()
    print(f"\n[0] Gateway: {info['serverInfo']['name']} v{info['serverInfo']['version']}")

    print("\n[1] Available tools:")
    tools = client.list_tools()
    for t in tools:
        print(f"    - {t['name']}: {t.get('description', '')[:60]}")

    print("\n[2] Querying all users...")
    result = client.execute_tool("database.query", {
        "query": "SELECT id, name, email, role FROM users ORDER BY id"
    })
    assert not _denied(result), f"Expected allowed, got: {_text(result)}"
    data = json.loads(_text(result))
    rows = data.get("rows", [])
    print(f"    {len(rows)} users found:")
    for row in rows:
        print(f"      id={row['id']}  name={row['name']:<10}  role={row['role']}")

    print("\n[3] Querying engineers only...")
    result = client.execute_tool("database.query", {
        "query": "SELECT name, email FROM users WHERE role = 'engineer'"
    })
    assert not _denied(result), f"Expected allowed, got: {_text(result)}"
    data = json.loads(_text(result))
    engineers = data.get("rows", [])
    print(f"    Engineers: {[r['name'] for r in engineers]}")

    print("\n[4] Attempting a write (DELETE) — should be denied by gateway...")
    result = client.execute_tool("database.query", {"query": "DELETE FROM users WHERE id = 1"})
    assert _denied(result), f"Expected denied, got: {result}"
    print(f"    Denied as expected: {_text(result)}")

    print("\n[5] Attempting logs.fetch (should be denied)...")
    result = client.execute_tool("logs.fetch", {"namespace": "ai-system"})
    assert _denied(result), f"Expected denied, got: {result}"
    print(f"    Denied as expected: {_text(result)}")

    print("\nAnalyst agent finished.")


if __name__ == "__main__":
    main()
