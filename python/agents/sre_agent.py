#!/usr/bin/env python3
"""SRE Agent — fetches real pod logs, confirms database access is denied."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from sdk.client import AIToolClient

GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://ai-tool-gateway.ai-system.svc.cluster.local")
NAMESPACE = os.environ.get("LOG_NAMESPACE", "ai-system")
POD = os.environ.get("LOG_POD", "")  # if empty, agent discovers pods first


def main():
    client = AIToolClient(GATEWAY_URL, "sre-agent")

    print("=== SRE Agent ===")

    print("\n[1] Available tools:")
    tools = client.list_tools()
    for t in tools:
        print(f"    - {t['name']}")

    # If no specific pod given, discover one.
    target_pod = POD
    if not target_pod:
        print(f"\n[2] Discovering pods in namespace '{NAMESPACE}'...")
        discovery = client.execute_tool("logs.fetch", {"namespace": NAMESPACE})
        if discovery.get("decision") == "allowed":
            pods = discovery.get("result", {}).get("pods", [])
            print(f"    Found pods: {pods}")
            # Pick the gateway pod for a concrete demo
            target_pod = next((p for p in pods if "ai-tool-gateway" in p), pods[0] if pods else "")

    if target_pod:
        print(f"\n[3] Fetching last 20 lines of logs from pod '{target_pod}'...")
        result = client.execute_tool("logs.fetch", {
            "namespace": NAMESPACE,
            "pod": target_pod,
            "tail_lines": 20,
        })
        if result.get("decision") == "allowed":
            logs = result["result"].get("logs", "")
            print(f"    --- logs (last 20 lines) ---")
            for line in logs.strip().splitlines()[-5:]:  # show last 5 for brevity
                print(f"    {line}")
            print(f"    ... ({len(logs.splitlines())} total lines)")
        else:
            print(f"    Unexpected denial: {result}")

    print("\n[4] Attempting database.query (should be denied)...")
    result = client.execute_tool("database.query", {"query": "SELECT * FROM users"})
    assert result.get("decision") == "denied", f"Expected denied, got: {result}"
    print(f"    Denied as expected: {result['reason']}")

    print("\nSRE agent finished.")


if __name__ == "__main__":
    main()
