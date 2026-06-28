package main

import "net/http"

// agentFromRequest extracts the agent name from the X-Agent-Name header.
func agentFromRequest(r *http.Request) string {
	return r.Header.Get("X-Agent-Name")
}
