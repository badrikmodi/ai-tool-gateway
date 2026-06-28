"""AI Tool Gateway Python SDK client."""
from __future__ import annotations

import json
from typing import Any
import urllib.request
import urllib.error


class AIToolClient:
    """Simple client for the AI Tool Gateway MCP-style API."""

    def __init__(self, gateway_url: str, agent_name: str):
        self.gateway_url = gateway_url.rstrip("/")
        self.agent_name = agent_name

    def _headers(self) -> dict:
        return {
            "X-Agent-Name": self.agent_name,
            "Content-Type": "application/json",
        }

    def list_tools(self) -> list[dict]:
        url = f"{self.gateway_url}/mcp/tools"
        req = urllib.request.Request(url, headers=self._headers(), method="GET")
        try:
            with urllib.request.urlopen(req) as resp:
                data = json.loads(resp.read())
                return data.get("tools", [])
        except urllib.error.HTTPError as e:
            body = json.loads(e.read())
            return body

    def execute_tool(self, tool: str, arguments: dict[str, Any]) -> dict:
        url = f"{self.gateway_url}/mcp/tools/execute"
        payload = json.dumps({"tool": tool, "arguments": arguments}).encode()
        req = urllib.request.Request(url, data=payload, headers=self._headers(), method="POST")
        try:
            with urllib.request.urlopen(req) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return json.loads(e.read())
