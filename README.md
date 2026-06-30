# AI Tool Gateway

A Kubernetes-native gateway that gives AI agents **policy-controlled, identity-verified** access to real tools, exposed over the **Model Context Protocol (MCP, JSON-RPC 2.0)**. Runs and is tested end-to-end on a local Kind cluster.

## Architecture

```
AI Agent (pod)
    │  POST /mcp/v1   (MCP JSON-RPC 2.0)
    │  Authorization: Bearer <ServiceAccount JWT>
    ▼
Go Tool Gateway
    ├── verify identity    (Kubernetes TokenReview — validates the JWT)
    ├── list allowed tools (tools/list, filtered by policy)
    ├── authorize call     (tools/call, deny-by-default policy check)
    ├── enforce read-only  (blocks INSERT/UPDATE/DELETE/… on read-only tools)
    ├── execute directly   (no backend hop — gateway owns the tool)
    └── audit decision     (stdout structured log)
    │
    ├──► Kubernetes API   (logs.fetch — reads real pod logs)
    └──► PostgreSQL       (database.query — runs real SQL)

Control plane:
    ToolAccessPolicy CR → Go Operator → ConfigMap (ai-tool-gateway-policy) → Gateway hot-reload
```

The gateway executes tools itself (single hop). Identity comes from the agent's Kubernetes ServiceAccount token, verified server-side — a caller cannot impersonate another agent by setting a header.

## Prerequisites

- [Go](https://go.dev/) 1.26+
- [Docker](https://www.docker.com/)
- [Kind](https://kind.sigs.k8s.io/) v0.20+
- [kubectl](https://kubernetes.io/docs/tasks/tools/)
- Python 3.10+ with `pytest` (`pip install pytest`)

## Quickstart

```bash
make kind-create     # create the Kind cluster
make docker-build    # build operator + gateway images
make kind-load       # load images into Kind (no registry needed)
make deploy          # install CRD, operator, gateway, PostgreSQL, agent SAs
make deploy-samples  # apply ToolAccessPolicy CRs
make test-e2e        # run the pytest end-to-end suite
```

## The single CRD

Only one CRD drives the system — `ToolAccessPolicy`. Tool definitions and audit
records are not CRDs (tools live in the gateway's built-in registry; audit is a log).

```yaml
apiVersion: ai.ai.security.dev/v1alpha1
kind: ToolAccessPolicy
metadata:
  name: sre-agent-policy
  namespace: ai-system
spec:
  agentRef: sre-agent      # matches the agent's ServiceAccount name
  allow:
    - logs.fetch
  deny:
    - database.query
```

## MCP API

All traffic is JSON-RPC 2.0 to a single endpoint: `POST /mcp/v1`.

| Method | Purpose |
|---|---|
| `initialize` | Handshake; returns server info + capabilities |
| `tools/list` | Returns the tools this agent may call, each with a JSON Schema `inputSchema` |
| `tools/call` | Executes a tool; returns an MCP `content` array (or `isError: true` on denial) |

Example `tools/call`:

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": { "name": "logs.fetch", "arguments": { "namespace": "ai-system" } }
}
```

## Built-in tools

| Tool | Backed by | Read-only |
|---|---|---|
| `logs.fetch` | Kubernetes API (real pod logs) | yes |
| `database.query` | PostgreSQL (real SQL) | yes — write statements rejected |

## Identity & authentication

- **Primary:** `Authorization: Bearer <token>` where the token is a Kubernetes
  ServiceAccount JWT. The gateway verifies it via the `TokenReview` API and maps
  the ServiceAccount name to a `ToolAccessPolicy`. In-cluster pods get this token
  automatically at `/var/run/secrets/kubernetes.io/serviceaccount/token`.
- **Dev fallback:** the unverified `X-Agent-Name` header is honored only when the
  gateway is started with `ALLOW_HEADER_AUTH=true`. Off by default.

## Policy model

- **Deny by default.**
- `spec.allow` lists callable tools; `spec.deny` explicitly blocks them.
- Read-only tools reject `INSERT/UPDATE/DELETE/DROP/ALTER/CREATE/TRUNCATE`.
- Policy changes propagate through the ConfigMap and hot-reload in the gateway —
  no agent or gateway restart required.

## Troubleshooting

```bash
kubectl -n ai-system get pods
kubectl -n ai-system logs deploy/ai-tool-gateway
kubectl -n ai-system logs deploy/ai-tool-operator-controller-manager
kubectl -n ai-system get configmap ai-tool-gateway-policy -o yaml

# Manual MCP call via port-forward + a real token
kubectl -n ai-system port-forward svc/ai-tool-gateway 8080:80 &
TOKEN=$(kubectl -n ai-system create token sre-agent)
curl -s -X POST http://localhost:8080/mcp/v1 \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | jq .
```

## Project structure

```
ai-tool-gateway/
├── api/v1alpha1/          # ToolAccessPolicy CRD type
├── cmd/main.go            # Operator entrypoint
├── internal/controller/   # PolicyReconciler (CR → ConfigMap)
├── gateway/               # Tool Gateway (Go HTTP server)
│   ├── main.go            # Server bootstrap + routing
│   ├── jsonrpc.go         # JSON-RPC 2.0 types + MCP dispatcher
│   ├── handlers.go        # initialize / tools/list / tools/call
│   ├── auth.go            # Bearer JWT (primary) + header fallback
│   ├── identity.go        # TokenReview-based JWT verification
│   ├── policy.go          # Policy store with hot reload
│   ├── executor.go        # Built-in tool registry + direct execution
│   └── audit.go           # Decision logging
├── python/
│   ├── agents/            # Demo agents (sre_agent.py, analyst_agent.py)
│   └── sdk/client.py      # Python MCP SDK (auto-reads in-cluster token)
├── config/
│   ├── crd/bases/         # Generated CRD YAML
│   ├── rbac/              # Operator RBAC
│   └── manager/           # Operator Deployment
├── test/
│   ├── kind/kind-config.yaml
│   ├── manifests/         # namespace, gateway, postgres, serviceaccounts, policies
│   └── e2e/test_e2e.py    # pytest end-to-end suite
├── Dockerfile.operator
├── Dockerfile.gateway
└── Makefile
```
