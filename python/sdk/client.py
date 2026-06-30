"""AI Tool Gateway Python SDK — MCP JSON-RPC 2.0 over HTTP with JWT auth."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

# Standard Kubernetes in-cluster token mount path.
_K8S_TOKEN_PATH = "/var/run/secrets/kubernetes.io/serviceaccount/token"


class AIToolClient:
    """Client for the AI Tool Gateway (MCP JSON-RPC 2.0 over HTTP).

    Authentication priority:
    1. Explicit ``token`` kwarg — pass any string token.
    2. ``token_path`` — read token from a file (default: Kubernetes SA token mount).
    3. Reads the in-cluster SA token automatically when running inside a pod.

    Falls back to ``X-Agent-Name`` header only when ``agent_name`` is given and
    no token is available (requires ``ALLOW_HEADER_AUTH=true`` on the gateway).
    """

    PROTOCOL_VERSION = "2024-11-05"

    def __init__(
        self,
        gateway_url: str,
        agent_name: str = "",
        token: str = "",
        token_path: str = "",
    ):
        self.gateway_url = gateway_url.rstrip("/")
        self.agent_name = agent_name
        self._explicit_token = token
        self._token_path = token_path or _K8S_TOKEN_PATH
        self._id = 0

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _next_id(self) -> int:
        self._id += 1
        return self._id

    def _bearer_token(self) -> str:
        if self._explicit_token:
            return self._explicit_token
        if os.path.exists(self._token_path):
            with open(self._token_path) as f:
                return f.read().strip()
        return ""

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        token = self._bearer_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        elif self.agent_name:
            # Insecure fallback — only works when ALLOW_HEADER_AUTH=true on gateway.
            headers["X-Agent-Name"] = self.agent_name
        return headers

    def _call(self, method: str, params: Any = None) -> Any:
        body: dict[str, Any] = {
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": method,
        }
        if params is not None:
            body["params"] = params

        payload = json.dumps(body).encode()
        url = f"{self.gateway_url}/mcp/v1"
        req = urllib.request.Request(
            url, data=payload, headers=self._headers(), method="POST"
        )
        try:
            with urllib.request.urlopen(req) as resp:
                rpc_resp = json.loads(resp.read())
        except urllib.error.HTTPError as e:
            rpc_resp = json.loads(e.read())

        if "error" in rpc_resp:
            raise MCPError(rpc_resp["error"])
        return rpc_resp.get("result")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def initialize(self) -> dict:
        """MCP handshake — confirms protocol version and server capabilities."""
        return self._call("initialize", {
            "protocolVersion": self.PROTOCOL_VERSION,
            "clientInfo": {"name": "ai-tool-gateway-sdk", "version": "1.0.0"},
            "capabilities": {},
        })

    def list_tools(self) -> list[dict]:
        """Return tools this agent is allowed to call (with inputSchema)."""
        result = self._call("tools/list")
        return result.get("tools", []) if result else []

    def execute_tool(self, tool: str, arguments: dict[str, Any]) -> dict:
        """Call a tool. Returns the result dict; sets ``isError=True`` on denial."""
        return self._call("tools/call", {"name": tool, "arguments": arguments})


class MCPError(Exception):
    """Raised when the server returns a JSON-RPC error object (not a tool denial)."""

    def __init__(self, error: dict):
        self.code = error.get("code")
        self.message = error.get("message", "unknown error")
        super().__init__(f"MCP error {self.code}: {self.message}")
