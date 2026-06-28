"""End-to-end tests for the AI Tool Gateway on Kind."""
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


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def kubectl(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    cmd = ["kubectl", *args]
    return subprocess.run(cmd, capture_output=True, text=True, check=check)


def wait_for_deployment(name: str, namespace: str = NAMESPACE, timeout: int = 120):
    kubectl(
        "rollout", "status", f"deployment/{name}",
        "-n", namespace,
        f"--timeout={timeout}s",
    )


def call_gateway(agent: str, path: str, method: str = "GET", body: dict | None = None) -> dict:
    url = f"{GATEWAY_BASE}{path}"
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"X-Agent-Name": agent, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def gateway_pod_restarts() -> int:
    result = kubectl("get", "pods", "-n", NAMESPACE, "-l", "app=ai-tool-gateway", "-o", "json")
    items = json.loads(result.stdout).get("items", [])
    if not items:
        return 0
    pod = items[0]
    containers = pod.get("status", {}).get("containerStatuses", [])
    return sum(c.get("restartCount", 0) for c in containers)


def wait_for_policy_in_gateway(agent: str, expected_tool: str, timeout: int = 90):
    """Poll gateway until it returns the expected tool for the agent."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = call_gateway(agent, "/mcp/tools")
        tools = [t["name"] for t in resp.get("tools", [])]
        if expected_tool in tools:
            return
        time.sleep(3)
    raise TimeoutError(f"Gateway did not show {expected_tool} for {agent} within {timeout}s")


# ---------------------------------------------------------------------------
# Session-scoped port-forward
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session", autouse=True)
def port_forward():
    """Start a port-forward to the gateway service for the entire test session."""
    proc = subprocess.Popen(
        [
            "kubectl", "port-forward", "-n", NAMESPACE,
            "svc/ai-tool-gateway", f"{GATEWAY_LOCAL_PORT}:80",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    # Wait until the gateway is reachable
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


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestInfrastructure:
    def test_01_crds_installed(self):
        result = kubectl("get", "crds")
        crds = result.stdout
        assert "agentprofiles.ai.ai.security.dev" in crds
        assert "tooldefinitions.ai.ai.security.dev" in crds
        assert "toolaccesspolicies.ai.ai.security.dev" in crds
        assert "toolexecutions.ai.ai.security.dev" in crds

    def test_02_operator_running(self):
        result = kubectl("get", "deployment", "ai-tool-operator-controller-manager", "-n", NAMESPACE)
        assert "ai-tool-operator-controller-manager" in result.stdout
        wait_for_deployment("ai-tool-operator-controller-manager")

    def test_03_gateway_running(self):
        result = kubectl("get", "deployment", "ai-tool-gateway", "-n", NAMESPACE)
        assert "ai-tool-gateway" in result.stdout
        wait_for_deployment("ai-tool-gateway")

    def test_04_mock_backends_running(self):
        for svc in ("logs-service", "db-service"):
            result = kubectl("get", "deployment", svc, "-n", NAMESPACE)
            assert svc in result.stdout
            wait_for_deployment(svc)

    def test_05_sample_crs_exist(self):
        kubectl("get", "agentprofile", "sre-agent", "-n", NAMESPACE)
        kubectl("get", "agentprofile", "analyst-agent", "-n", NAMESPACE)
        kubectl("get", "tooldefinition", "logs-fetch", "-n", NAMESPACE)
        kubectl("get", "tooldefinition", "database-query", "-n", NAMESPACE)
        kubectl("get", "toolaccesspolicy", "sre-agent-policy", "-n", NAMESPACE)
        kubectl("get", "toolaccesspolicy", "analyst-agent-policy", "-n", NAMESPACE)

    def test_06_operator_generated_configmap(self):
        result = kubectl(
            "get", "configmap", "ai-tool-gateway-policy",
            "-n", NAMESPACE,
            "-o", "jsonpath={.data.policy\\.yaml}",
        )
        policy_yaml = result.stdout
        assert "sre-agent" in policy_yaml
        assert "logs.fetch" in policy_yaml
        assert "analyst-agent" in policy_yaml
        assert "database.query" in policy_yaml


class TestToolAccess:
    def test_07_sre_sees_only_logs_tool(self):
        # Ensure gateway has loaded the current policy
        wait_for_policy_in_gateway("sre-agent", "logs.fetch")
        resp = call_gateway("sre-agent", "/mcp/tools")
        tools = [t["name"] for t in resp.get("tools", [])]
        assert "logs.fetch" in tools, f"Expected logs.fetch in {tools}"
        assert "database.query" not in tools, f"Expected database.query NOT in {tools}"

    def test_08_analyst_sees_only_database_tool(self):
        wait_for_policy_in_gateway("analyst-agent", "database.query")
        resp = call_gateway("analyst-agent", "/mcp/tools")
        tools = [t["name"] for t in resp.get("tools", [])]
        assert "database.query" in tools, f"Expected database.query in {tools}"
        assert "logs.fetch" not in tools, f"Expected logs.fetch NOT in {tools}"

    def test_09_sre_can_fetch_logs(self):
        resp = call_gateway(
            "sre-agent", "/mcp/tools/execute", method="POST",
            body={"tool": "logs.fetch", "arguments": {"namespace": "default", "pod": "example-app"}},
        )
        assert resp.get("decision") == "allowed", f"Got: {resp}"

    def test_10_sre_cannot_query_database(self):
        resp = call_gateway(
            "sre-agent", "/mcp/tools/execute", method="POST",
            body={"tool": "database.query", "arguments": {"query": "SELECT * FROM users LIMIT 5"}},
        )
        assert resp.get("decision") == "denied", f"Got: {resp}"

    def test_11_analyst_can_query_database(self):
        resp = call_gateway(
            "analyst-agent", "/mcp/tools/execute", method="POST",
            body={"tool": "database.query", "arguments": {"query": "SELECT * FROM users LIMIT 5"}},
        )
        assert resp.get("decision") == "allowed", f"Got: {resp}"

    def test_12_analyst_cannot_fetch_logs(self):
        resp = call_gateway(
            "analyst-agent", "/mcp/tools/execute", method="POST",
            body={"tool": "logs.fetch", "arguments": {"namespace": "default", "pod": "example-app"}},
        )
        assert resp.get("decision") == "denied", f"Got: {resp}"

    def test_13_database_write_query_denied(self):
        resp = call_gateway(
            "analyst-agent", "/mcp/tools/execute", method="POST",
            body={"tool": "database.query", "arguments": {"query": "DELETE FROM users"}},
        )
        assert resp.get("decision") == "denied", f"Got: {resp}"
        assert "read-only" in resp.get("reason", "").lower(), f"Got: {resp}"

    def test_14_unknown_agent_denied(self):
        resp = call_gateway(
            "unknown-agent", "/mcp/tools/execute", method="POST",
            body={"tool": "logs.fetch", "arguments": {}},
        )
        assert resp.get("decision") == "denied", f"Got: {resp}"

    def test_15_unknown_tool_denied(self):
        resp = call_gateway(
            "sre-agent", "/mcp/tools/execute", method="POST",
            body={"tool": "shell.execute", "arguments": {"command": "whoami"}},
        )
        assert resp.get("decision") == "denied", f"Got: {resp}"


class TestAudit:
    def test_16_audit_records_created(self):
        time.sleep(3)  # Allow audit goroutines to complete
        result = kubectl("get", "toolexecutions", "-n", NAMESPACE)
        output = result.stdout
        assert "allowed" in output or "denied" in output, f"No ToolExecution records:\n{output}"


class TestDynamicPolicy:
    def test_17_dynamic_policy_update(self):
        restarts_before = gateway_pod_restarts()

        # Patch SRE policy to also allow database.query
        kubectl(
            "patch", "toolaccesspolicy", "sre-agent-policy",
            "-n", NAMESPACE,
            "--type", "merge",
            "-p", '{"spec":{"allow":["logs.fetch","database.query"],"deny":[]}}',
        )

        # Wait for: operator reconcile → ConfigMap update → kubelet volume sync → gateway reload
        # ConfigMap volume mounts are updated by kubelet (default sync period ≤ 60s) + 5s file watcher
        wait_for_policy_in_gateway("sre-agent", "database.query", timeout=120)

        # SRE should now be allowed to call database.query
        resp = call_gateway(
            "sre-agent", "/mcp/tools/execute", method="POST",
            body={"tool": "database.query", "arguments": {"query": "SELECT * FROM users LIMIT 5"}},
        )
        assert resp.get("decision") == "allowed", f"Expected allowed after policy update, got: {resp}"

        # Gateway pod must not have restarted
        restarts_after = gateway_pod_restarts()
        assert restarts_after == restarts_before, (
            f"Gateway restarted: before={restarts_before}, after={restarts_after}"
        )

        # Restore original policy
        kubectl(
            "patch", "toolaccesspolicy", "sre-agent-policy",
            "-n", NAMESPACE,
            "--type", "merge",
            "-p", '{"spec":{"allow":["logs.fetch"],"deny":["database.query"]}}',
        )
