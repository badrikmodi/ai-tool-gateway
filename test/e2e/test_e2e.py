"""End-to-end tests for the AI Tool Gateway on Kind — MCP JSON-RPC 2.0 + JWT auth."""
from __future__ import annotations

import json
import subprocess
import time
import urllib.request
import urllib.error
import pytest

NAMESPACE = "ai-system"
GATEWAY_LOCAL_PORT = 18080
GATEWAY_BASE = f"http://localhost:{GATEWAY_LOCAL_PORT}"
MCP_ENDPOINT = f"{GATEWAY_BASE}/mcp/v1"

_rpc_id = 0


def _next_id() -> int:
    global _rpc_id
    _rpc_id += 1
    return _rpc_id


# ---------------------------------------------------------------------------
# Kubernetes helpers
# ---------------------------------------------------------------------------

def kubectl(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["kubectl", *args], capture_output=True, text=True, check=check)


def wait_for_deployment(name: str, namespace: str = NAMESPACE, timeout: int = 120):
    kubectl("rollout", "status", f"deployment/{name}", "-n", namespace, f"--timeout={timeout}s")


def get_sa_token(sa_name: str, duration: str = "1h") -> str:
    """Create a short-lived Kubernetes ServiceAccount token using TokenRequest API.
    This token is cryptographically signed by the cluster — the gateway verifies it
    via TokenReview.
    """
    result = kubectl("create", "token", sa_name, "-n", NAMESPACE, f"--duration={duration}")
    return result.stdout.strip()


# ---------------------------------------------------------------------------
# MCP / gateway helpers
# ---------------------------------------------------------------------------

def rpc_call(token: str, method: str, params: dict | None = None) -> dict:
    """Send one JSON-RPC 2.0 request authenticated with a real SA JWT."""
    body: dict = {"jsonrpc": "2.0", "id": _next_id(), "method": method}
    if params:
        body["params"] = params
    payload = json.dumps(body).encode()
    req = urllib.request.Request(
        MCP_ENDPOINT, data=payload, method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def rpc_call_header(agent: str, method: str, params: dict | None = None) -> dict:
    """Fallback helper that uses X-Agent-Name (requires ALLOW_HEADER_AUTH=true).
    Used only for the negative test that checks unknown agents are rejected.
    """
    body: dict = {"jsonrpc": "2.0", "id": _next_id(), "method": method}
    if params:
        body["params"] = params
    payload = json.dumps(body).encode()
    req = urllib.request.Request(
        MCP_ENDPOINT, data=payload, method="POST",
        headers={"X-Agent-Name": agent, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def list_tools(token: str) -> list[dict]:
    resp = rpc_call(token, "tools/list")
    return resp.get("result", {}).get("tools", [])


def call_tool(token: str, tool: str, arguments: dict) -> dict:
    resp = rpc_call(token, "tools/call", {"name": tool, "arguments": arguments})
    return resp.get("result", resp)


def is_denied(result: dict) -> bool:
    return bool(result.get("isError"))


def first_text(result: dict) -> str:
    content = result.get("content", [])
    return content[0].get("text", "") if content else ""


def gateway_pod_restarts() -> int:
    result = kubectl("get", "pods", "-n", NAMESPACE, "-l", "app=ai-tool-gateway", "-o", "json")
    items = json.loads(result.stdout).get("items", [])
    if not items:
        return 0
    containers = items[0].get("status", {}).get("containerStatuses", [])
    return sum(c.get("restartCount", 0) for c in containers)


def wait_for_policy(token: str, expected_tool: str, timeout: int = 90):
    """Poll tools/list until the agent can see expected_tool."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        names = [t["name"] for t in list_tools(token)]
        if expected_tool in names:
            return
        time.sleep(3)
    raise TimeoutError(f"Gateway did not surface {expected_tool} within {timeout}s")


# ---------------------------------------------------------------------------
# Session fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session", autouse=True)
def port_forward():
    proc = subprocess.Popen(
        ["kubectl", "port-forward", "-n", NAMESPACE, "svc/ai-tool-gateway",
         f"{GATEWAY_LOCAL_PORT}:80"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 30
    while time.time() < deadline:
        try:
            urllib.request.urlopen(f"{GATEWAY_BASE}/healthz", timeout=2)
            break
        except Exception:
            time.sleep(1)
    yield
    proc.terminate()
    proc.wait(timeout=5)


@pytest.fixture(scope="session")
def sre_token() -> str:
    return get_sa_token("sre-agent")


@pytest.fixture(scope="session")
def analyst_token() -> str:
    return get_sa_token("analyst-agent")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestInfrastructure:
    def test_01_crd_installed(self):
        result = kubectl("get", "crds")
        assert "toolaccesspolicies.ai.ai.security.dev" in result.stdout
        assert "agentprofiles.ai.ai.security.dev" not in result.stdout
        assert "tooldefinitions.ai.ai.security.dev" not in result.stdout
        assert "toolexecutions.ai.ai.security.dev" not in result.stdout

    def test_02_operator_running(self):
        wait_for_deployment("ai-tool-operator-controller-manager")

    def test_03_gateway_running(self):
        wait_for_deployment("ai-tool-gateway")

    def test_04_postgres_running(self):
        wait_for_deployment("postgres")

    def test_05_policies_exist(self):
        kubectl("get", "toolaccesspolicy", "sre-agent-policy", "-n", NAMESPACE)
        kubectl("get", "toolaccesspolicy", "analyst-agent-policy", "-n", NAMESPACE)

    def test_05b_service_accounts_exist(self):
        kubectl("get", "serviceaccount", "sre-agent", "-n", NAMESPACE)
        kubectl("get", "serviceaccount", "analyst-agent", "-n", NAMESPACE)

    def test_06_operator_generated_configmap(self):
        result = kubectl(
            "get", "configmap", "ai-tool-gateway-policy",
            "-n", NAMESPACE, "-o", "jsonpath={.data.policy\\.yaml}",
        )
        policy = result.stdout
        assert "sre-agent" in policy
        assert "logs.fetch" in policy
        assert "analyst-agent" in policy
        assert "database.query" in policy

    def test_06b_mcp_initialize(self, sre_token):
        resp = rpc_call(sre_token, "initialize", {
            "protocolVersion": "2024-11-05",
            "clientInfo": {"name": "test", "version": "0"},
            "capabilities": {},
        })
        assert "result" in resp, resp
        assert resp["result"]["protocolVersion"] == "2024-11-05"
        assert resp["result"]["serverInfo"]["name"] == "ai-tool-gateway"

    def test_06c_invalid_token_rejected(self):
        """A garbage JWT must not grant any access."""
        resp = rpc_call("this.is.not.a.valid.jwt", "tools/list")
        # The gateway returns either a JSON-RPC error or an empty tools list
        # (unknown agent). In either case, no tools should be visible.
        result_tools = resp.get("result", {}).get("tools", [])
        assert result_tools == [] or "error" in resp, resp

    def test_06d_no_auth_rejected(self):
        """Requests without any credentials must be rejected."""
        body = json.dumps({"jsonrpc": "2.0", "id": _next_id(), "method": "tools/list"}).encode()
        req = urllib.request.Request(
            MCP_ENDPOINT, data=body, method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
        result_tools = data.get("result", {}).get("tools", [])
        assert result_tools == [] or "error" in data, data


class TestToolAccess:
    def test_07_sre_sees_only_logs_tool(self, sre_token):
        wait_for_policy(sre_token, "logs.fetch")
        tools = [t["name"] for t in list_tools(sre_token)]
        assert "logs.fetch" in tools
        assert "database.query" not in tools

    def test_07b_tools_have_schema(self, sre_token):
        tools = list_tools(sre_token)
        for t in tools:
            assert "inputSchema" in t, f"Missing inputSchema on {t['name']}"
            assert t["inputSchema"].get("type") == "object"

    def test_08_analyst_sees_only_database_tool(self, analyst_token):
        wait_for_policy(analyst_token, "database.query")
        tools = [t["name"] for t in list_tools(analyst_token)]
        assert "database.query" in tools
        assert "logs.fetch" not in tools

    def test_09_sre_can_fetch_logs(self, sre_token):
        result = call_tool(sre_token, "logs.fetch", {"namespace": "ai-system"})
        assert not is_denied(result), first_text(result)

    def test_10_sre_cannot_query_database(self, sre_token):
        result = call_tool(sre_token, "database.query", {"query": "SELECT * FROM users LIMIT 5"})
        assert is_denied(result), result
        assert "denied" in first_text(result).lower()

    def test_11_analyst_can_query_database(self, analyst_token):
        result = call_tool(analyst_token, "database.query",
                           {"query": "SELECT * FROM users LIMIT 5"})
        assert not is_denied(result), first_text(result)
        data = json.loads(first_text(result))
        assert "rows" in data

    def test_12_analyst_cannot_fetch_logs(self, analyst_token):
        result = call_tool(analyst_token, "logs.fetch", {"namespace": "ai-system"})
        assert is_denied(result), result

    def test_13_database_write_query_denied(self, analyst_token):
        result = call_tool(analyst_token, "database.query", {"query": "DELETE FROM users"})
        assert is_denied(result), result
        assert "read-only" in first_text(result).lower()

    def test_14_unknown_token_denied(self):
        result = call_tool("eyJhbGciOiJSUzI1NiJ9.fake.sig", "logs.fetch", {})
        assert is_denied(result) or result == {}, result

    def test_15_unknown_tool_denied(self, sre_token):
        result = call_tool(sre_token, "shell.execute", {"command": "whoami"})
        assert is_denied(result), result

    def test_15b_unknown_method_returns_rpc_error(self, sre_token):
        resp = rpc_call(sre_token, "nonexistent/method")
        assert "error" in resp, resp
        assert resp["error"]["code"] == -32601


class TestDynamicPolicy:
    def test_16_dynamic_policy_update(self, sre_token):
        restarts_before = gateway_pod_restarts()

        kubectl("patch", "toolaccesspolicy", "sre-agent-policy", "-n", NAMESPACE,
                "--type", "merge",
                "-p", '{"spec":{"allow":["logs.fetch","database.query"],"deny":[]}}')

        wait_for_policy(sre_token, "database.query", timeout=120)

        result = call_tool(sre_token, "database.query",
                           {"query": "SELECT * FROM users LIMIT 5"})
        assert not is_denied(result), f"Expected allowed after policy update: {first_text(result)}"

        assert gateway_pod_restarts() == restarts_before, "Gateway pod restarted unexpectedly"

        # Restore original policy
        kubectl("patch", "toolaccesspolicy", "sre-agent-policy", "-n", NAMESPACE,
                "--type", "merge",
                "-p", '{"spec":{"allow":["logs.fetch"],"deny":["database.query"]}}')
