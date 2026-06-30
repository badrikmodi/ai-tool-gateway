#!/usr/bin/env python3
"""SRE Agent — fetches real pod logs, confirms database access is denied."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from sdk.client import AIToolClient, MCPError

GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://ai-tool-gateway.ai-system.svc.cluster.local")
NAMESPACE = os.environ.get("LOG_NAMESPACE", "ai-system")
POD = os.environ.get("LOG_POD", "")  # if empty, agent discovers pods first


def _text(result: dict) -> str:
    """Extract plain text from an MCP tools/call result."""
    if result and result.get("content"):
        return result["content"][0].get("text", "")
    return ""


def _denied(result: dict) -> bool:
    return bool(result and result.get("isError"))


def main():
    client = AIToolClient(GATEWAY_URL, "sre-agent")

    print("=== SRE Agent (MCP JSON-RPC 2.0) ===")

    # MCP handshake
    info = client.initialize()
    print(f"\n[0] Gateway: {info['serverInfo']['name']} v{info['serverInfo']['version']}")

    print("\n[1] Available tools:")
    tools = client.list_tools()
    for t in tools:
        print(f"    - {t['name']}: {t.get('description', '')[:60]}")

    # Discover pods if none given
    target_pod = POD
    if not target_pod:
        print(f"\n[2] Discovering pods in namespace '{NAMESPACE}'...")
        discovery = client.execute_tool("logs.fetch", {"namespace": NAMESPACE})
        if not _denied(discovery):
            data = json.loads(_text(discovery))
            pods = data.get("pods", [])
            print(f"    Found pods: {pods}")
            target_pod = next((p for p in pods if "ai-tool-gateway" in p), pods[0] if pods else "")

    if target_pod:
        print(f"\n[3] Fetching last 20 log lines from pod '{target_pod}'...")
        result = client.execute_tool("logs.fetch", {
            "namespace": NAMESPACE,
            "pod": target_pod,
            "tail_lines": 20,
        })
        if not _denied(result):
            logs_text = _text(result)
            data = json.loads(logs_text)
            logs = data.get("logs", "")
            lines = logs.strip().splitlines()
            print(f"    --- logs ({len(lines)} lines) ---")
            for line in lines[-5:]:
                print(f"    {line}")
        else:
            print(f"    Unexpected denial: {_text(result)}")

    print("\n[4] Attempting database.query (should be denied)...")
    result = client.execute_tool("database.query", {"query": "SELECT * FROM users"})
    assert _denied(result), f"Expected denied, got: {result}"
    print(f"    Denied as expected: {_text(result)}")

    print("\nSRE agent finished.")


if __name__ == "__main__":
    main()
