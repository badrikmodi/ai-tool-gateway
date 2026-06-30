package main

import (
	"fmt"
	"net/http"
	"os"
	"strings"
)

// allowHeaderAuth gates the insecure X-Agent-Name header fallback.
// Set ALLOW_HEADER_AUTH=true only in development/testing environments.
var allowHeaderAuth = os.Getenv("ALLOW_HEADER_AUTH") == "true"

// agentFromRequest extracts the verified agent identity from the request.
//
// Priority:
//  1. Authorization: Bearer <k8s-service-account-JWT>
//     → verified cryptographically via the Kubernetes TokenReview API.
//     The agent name is the ServiceAccount name in the JWT subject claim.
//  2. X-Agent-Name header (only when ALLOW_HEADER_AUTH=true)
//     → unverified, plain-text; use only in dev/test environments.
func (s *Server) agentFromRequest(r *http.Request) string {
	if auth := r.Header.Get("Authorization"); strings.HasPrefix(auth, "Bearer ") {
		token := strings.TrimPrefix(auth, "Bearer ")
		agent, err := verifyServiceAccountToken(r.Context(), s.k8s, token)
		if err != nil {
			fmt.Fprintf(os.Stderr, "jwt auth failed: %v\n", err)
			return ""
		}
		return agent
	}

	if allowHeaderAuth {
		return r.Header.Get("X-Agent-Name")
	}

	return ""
}
