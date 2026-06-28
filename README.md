# AI Tool Gateway

A Kubernetes-native AI Tool Gateway with CRDs, an Operator, MCP-style tool access, and end-to-end testing on Kind.

## Architecture

```
Python Agent
    │
    │  MCP-style HTTP
    ▼
Go Tool Gateway
    ├── authenticate agent   (X-Agent-Name header)
    ├── list allowed tools   (GET /mcp/tools)
    ├── authorize execution  (policy check)
    ├── validate input       (read-only enforcement)
    ├── route request        (forward to backend)
    └── audit result         (ToolExecution CR)
    │
    ▼
Python Mock Backends
    ├── Logs Service  (:8081/fetch)
    └── Database Service (:8082/query)

Control plane:
    CRDs → Go Operator → ConfigMap → Gateway (hot reload)
```

## Prerequisites

- [Go](https://go.dev/) 1.21+
- [Docker](https://www.docker.com/)
- [Kind](https://kind.sigs.k8s.io/) v0.20+
- [kubectl](https://kubernetes.io/docs/tasks/tools/)
- [kubebuilder](https://book.kubebuilder.io/quick-start.html) v4+
- Python 3.10+ with `pytest` (`pip install pytest`)

## Quickstart

```bash
# 1. Create the Kind cluster
make kind-create

# 2. Build all Docker images
make docker-build

# 3. Load images into Kind (no registry needed)
make kind-load

# 4. Install CRDs and deploy all components
make deploy

# 5. Create sample agents, tools, and policies
make deploy-samples

# 6. Run end-to-end tests
make test-e2e
```

## CRDs

| Kind | Short | Description |
|---|---|---|
| `AgentProfile` | `ap` | AI agent identity |
| `ToolDefinition` | `td` | Tool exposed by the gateway |
| `ToolAccessPolicy` | `tap` | Which agent can call which tools |
| `ToolExecution` | `te` | Audit record of every tool call |

## API

### List tools
```
GET /mcp/tools
X-Agent-Name: sre-agent
```

### Execute tool
```
POST /mcp/tools/execute
X-Agent-Name: sre-agent
Content-Type: application/json

{"tool": "logs.fetch", "arguments": {"namespace": "default", "pod": "example-app"}}
```

## Policy model

- Deny by default.
- `ToolAccessPolicy.spec.allow` lists tools an agent may call.
- `ToolAccessPolicy.spec.deny` explicitly blocks tools.
- `ToolDefinition.spec.constraints.readOnly: true` rejects write queries (INSERT/UPDATE/DELETE/DROP/ALTER/CREATE/TRUNCATE) before they reach the backend.
- Policy changes propagate via ConfigMap without restarting agents or the gateway.

## Troubleshooting

```bash
# Check pod status
kubectl -n ai-system get pods

# Gateway logs
kubectl -n ai-system logs deploy/ai-tool-gateway

# Operator logs
kubectl -n ai-system logs deploy/ai-tool-operator-controller-manager

# Inspect generated policy
kubectl -n ai-system get configmap ai-tool-gateway-policy -o yaml

# List audit records
kubectl -n ai-system get toolexecutions

# Quick curl test (run from your laptop via port-forward)
kubectl -n ai-system port-forward svc/ai-tool-gateway 8080:80 &
curl -s -H "X-Agent-Name: sre-agent" http://localhost:8080/mcp/tools | jq .
curl -s -H "X-Agent-Name: sre-agent" -X POST \
  -H "Content-Type: application/json" \
  -d '{"tool":"logs.fetch","arguments":{"namespace":"default","pod":"test"}}' \
  http://localhost:8080/mcp/tools/execute | jq .
```

## Project structure

```
ai-tool-gateway/
├── api/v1alpha1/          # CRD types (AgentProfile, ToolDefinition, ToolAccessPolicy, ToolExecution)
├── cmd/main.go            # Operator entrypoint
├── internal/controller/   # Operator reconcilers
├── gateway/               # Tool Gateway (Go HTTP server)
│   ├── main.go
│   ├── policy.go          # Policy store with hot reload
│   ├── auth.go            # Agent identity extraction
│   ├── handlers.go        # /mcp/tools and /mcp/tools/execute
│   └── audit.go           # ToolExecution CR creation + backend calls
├── python/
│   ├── agents/            # Demo agents (sre_agent.py, analyst_agent.py)
│   ├── backends/          # Mock services (logs_service.py, db_service.py)
│   └── sdk/client.py      # Python SDK
├── config/
│   ├── crd/bases/         # Generated CRD YAML
│   ├── rbac/              # Operator RBAC
│   └── manager/           # Operator Deployment
├── test/
│   ├── kind/kind-config.yaml
│   ├── manifests/         # Kubernetes manifests for deployment
│   └── e2e/test_e2e.py    # 17 pytest end-to-end tests
├── Dockerfile.operator
├── Dockerfile.gateway
├── Dockerfile.python-backends
└── Makefile
```
