#!/usr/bin/env python3
"""Analyst Agent demo: can query database, cannot fetch logs."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from sdk.client import AIToolClient

GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://ai-tool-gateway.ai-system.svc.cluster.local")


def main():
    client = AIToolClient(GATEWAY_URL, "analyst-agent")

    print("=== Analyst Agent ===")
    print("\n[1] Listing available tools...")
    tools = client.list_tools()
    print(f"    Tools: {tools}")

    print("\n[2] Calling database.query (should be allowed)...")
    result = client.execute_tool("database.query", {"query": "SELECT * FROM users LIMIT 5"})
    print(f"    Result: {result}")
    assert result.get("decision") == "allowed", f"Expected allowed, got: {result}"
    print("    ✓ database.query allowed as expected")

    print("\n[3] Attempting logs.fetch (should be denied)...")
    result = client.execute_tool("logs.fetch", {"namespace": "default", "pod": "example-app"})
    print(f"    Result: {result}")
    assert result.get("decision") == "denied", f"Expected denied, got: {result}"
    print("    ✓ logs.fetch denied as expected")

    print("\nAnalyst agent demo complete.")


if __name__ == "__main__":
    main()
