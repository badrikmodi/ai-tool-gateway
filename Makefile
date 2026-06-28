CLUSTER_NAME   := ai-tool-gateway
NAMESPACE      := ai-system
CRD_DIR        := config/crd/bases
MANIFEST_DIR   := test/manifests
IMG_OPERATOR   := ai-tool-gateway/operator:latest
IMG_GATEWAY    := ai-tool-gateway/gateway:latest
IMG_BACKENDS   := ai-tool-gateway/python-backends:latest

# ── Go tooling ──────────────────────────────────────────────────────────────
CONTROLLER_GEN := $(shell pwd)/bin/controller-gen
ENVTEST        := $(shell pwd)/bin/setup-envtest

.PHONY: all generate manifests build kind-create kind-delete \
        docker-build kind-load install-crds deploy deploy-samples \
        test-e2e clean fmt vet

all: build

# Generate deepcopy and other code artifacts
generate:
	$(CONTROLLER_GEN) object:headerFile="hack/boilerplate.go.txt",year=2026 paths="./..."

# Generate CRD manifests from types
manifests:
	$(CONTROLLER_GEN) rbac:roleName=manager-role crd webhook paths="./..." \
		output:crd:artifacts:config=$(CRD_DIR)

fmt:
	go fmt ./...

vet:
	go vet ./...

build: generate manifests fmt vet
	CGO_ENABLED=0 go build -o bin/manager ./cmd/...
	CGO_ENABLED=0 go build -o bin/gateway ./gateway/...

# ── Kind cluster ─────────────────────────────────────────────────────────────

kind-create:
	@echo "Creating Kind cluster '$(CLUSTER_NAME)'..."
	@if kind get clusters | grep -q "^$(CLUSTER_NAME)$$"; then \
		echo "  Cluster already exists, skipping."; \
	else \
		kind create cluster --config test/kind/kind-config.yaml; \
	fi
	@kubectl cluster-info --context kind-$(CLUSTER_NAME)

kind-delete:
	kind delete cluster --name $(CLUSTER_NAME)

# ── Docker images ─────────────────────────────────────────────────────────────

docker-build:
	@echo "Building Docker images..."
	docker build -f Dockerfile.operator   -t $(IMG_OPERATOR)  .
	docker build -f Dockerfile.gateway    -t $(IMG_GATEWAY)   .
	docker build -f Dockerfile.python-backends -t $(IMG_BACKENDS) .

kind-load:
	@echo "Loading images into Kind..."
	kind load docker-image $(IMG_OPERATOR)  --name $(CLUSTER_NAME)
	kind load docker-image $(IMG_GATEWAY)   --name $(CLUSTER_NAME)
	kind load docker-image $(IMG_BACKENDS)  --name $(CLUSTER_NAME)

# ── Kubernetes deployment ─────────────────────────────────────────────────────

install-crds:
	@echo "Installing CRDs..."
	kubectl apply -f $(CRD_DIR)/
	@echo "Waiting for CRDs to be established..."
	@for crd in agentprofiles tooldefinitions toolaccesspolicies toolexecutions; do \
		kubectl wait crd/$${crd}.ai.ai.security.dev \
			--for=condition=Established --timeout=60s; \
	done

deploy: install-crds
	@echo "Deploying namespace..."
	kubectl apply -f $(MANIFEST_DIR)/namespace.yaml
	@echo "Deploying operator RBAC..."
	kubectl apply -f config/rbac/operator-rbac.yaml
	@echo "Deploying operator..."
	kubectl apply -f config/manager/manager.yaml
	@echo "Deploying gateway..."
	kubectl apply -f $(MANIFEST_DIR)/gateway.yaml
	@echo "Deploying mock backends..."
	kubectl apply -f $(MANIFEST_DIR)/mock-backends.yaml
	@echo "Deploying agent service accounts..."
	kubectl apply -f $(MANIFEST_DIR)/agents.yaml
	@echo "Waiting for operator..."
	kubectl rollout status deployment/ai-tool-operator-controller-manager \
		-n $(NAMESPACE) --timeout=120s
	@echo "Waiting for backends..."
	kubectl rollout status deployment/logs-service -n $(NAMESPACE) --timeout=120s
	kubectl rollout status deployment/db-service   -n $(NAMESPACE) --timeout=120s

deploy-samples:
	@echo "Deploying sample CRs (tools and policies)..."
	kubectl apply -f $(MANIFEST_DIR)/tools.yaml
	kubectl apply -f $(MANIFEST_DIR)/policies.yaml
	@echo "Waiting for operator to reconcile ConfigMap..."
	@for i in $$(seq 1 30); do \
		if kubectl get configmap ai-tool-gateway-policy -n $(NAMESPACE) >/dev/null 2>&1; then \
			echo "  ConfigMap ready."; break; \
		fi; \
		echo "  Waiting... ($$i/30)"; sleep 2; \
	done
	@echo "Waiting for gateway to be ready..."
	kubectl rollout status deployment/ai-tool-gateway -n $(NAMESPACE) --timeout=120s

# ── End-to-end tests ─────────────────────────────────────────────────────────

test-e2e:
	@echo "Running E2E tests..."
	@kubectl config use-context kind-$(CLUSTER_NAME) >/dev/null 2>&1 || true
	python3 -m pytest test/e2e/test_e2e.py -v --tb=short

# ── Cleanup ───────────────────────────────────────────────────────────────────

clean:
	rm -rf bin/manager bin/gateway
	kind delete cluster --name $(CLUSTER_NAME) 2>/dev/null || true
