package main

import (
	"fmt"
	"net/http"
	"os"
	"time"
)

type Server struct {
	policy  *PolicyStore
	auditor *Auditor
}

func main() {
	policyFile := envOrDefault("POLICY_FILE", "/etc/gateway/policy.yaml")
	listenAddr := envOrDefault("LISTEN_ADDR", ":8080")
	reloadInterval := 5 * time.Second

	initClients()
	toolRegistry = buildToolRegistry()

	policy, err := newPolicyStoreWithRetry(policyFile, 60*time.Second)
	if err != nil {
		fmt.Fprintf(os.Stderr, "failed to load policy after retries: %v\n", err)
		os.Exit(1)
	}
	policy.StartWatcher(reloadInterval)

	srv := &Server{
		policy:  policy,
		auditor: NewAuditor(),
	}

	mux := http.NewServeMux()
	mux.HandleFunc("/mcp/tools", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodGet {
			http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
			return
		}
		srv.handleListTools(w, r)
	})
	mux.HandleFunc("/mcp/tools/execute", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
			return
		}
		srv.handleExecuteTool(w, r)
	})
	mux.HandleFunc("/healthz", func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte("ok"))
	})

	fmt.Printf("AI Tool Gateway listening on %s\n", listenAddr)
	if err := http.ListenAndServe(listenAddr, mux); err != nil {
		fmt.Fprintf(os.Stderr, "server error: %v\n", err)
		os.Exit(1)
	}
}

func newPolicyStoreWithRetry(filePath string, maxWait time.Duration) (*PolicyStore, error) {
	deadline := time.Now().Add(maxWait)
	for {
		ps, err := NewPolicyStore(filePath)
		if err == nil {
			return ps, nil
		}
		if time.Now().After(deadline) {
			return nil, err
		}
		fmt.Printf("policy file not ready (%v), retrying in 2s...\n", err)
		time.Sleep(2 * time.Second)
	}
}

func envOrDefault(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}
