#!/usr/bin/env python3
"""Analyst Agent — runs real SQL queries, confirms log access is denied."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from sdk.client import AIToolClient

GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://ai-tool-gateway.ai-system.svc.cluster.local")


def main():
    client = AIToolClient(GATEWAY_URL, "analyst-agent")

    print("=== Analyst Agent ===")

    print("\n[1] Available tools:")
    tools = client.list_tools()
    for t in tools:
        print(f"    - {t['name']}")

    print("\n[2] Querying all users...")
    result = client.execute_tool("database.query", {"query": "SELECT id, name, email, role FROM users ORDER BY id"})
    assert result.get("decision") == "allowed", f"Expected allowed, got: {result}"
    rows = result["result"]["rows"]
    print(f"    {len(rows)} users found:")
    for row in rows:
        print(f"      id={row['id']}  name={row['name']:<10}  role={row['role']}")

    print("\n[3] Querying engineers only...")
    result = client.execute_tool("database.query", {
        "query": "SELECT name, email FROM users WHERE role = 'engineer'"
    })
    assert result.get("decision") == "allowed", f"Expected allowed, got: {result}"
    engineers = result["result"]["rows"]
    print(f"    Engineers: {[r['name'] for r in engineers]}")

    print("\n[4] Attempting a write query (DELETE) — should be denied by gateway...")
    result = client.execute_tool("database.query", {"query": "DELETE FROM users WHERE id = 1"})
    assert result.get("decision") == "denied", f"Expected denied, got: {result}"
    print(f"    Denied as expected: {result['reason']}")

    print("\n[5] Attempting logs.fetch (should be denied)...")
    result = client.execute_tool("logs.fetch", {"namespace": "ai-system"})
    assert result.get("decision") == "denied", f"Expected denied, got: {result}"
    print(f"    Denied as expected: {result['reason']}")

    print("\nAnalyst agent finished.")


if __name__ == "__main__":
    main()
