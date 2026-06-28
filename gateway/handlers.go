package main

import (
	"encoding/json"
	"net/http"
	"strings"
)

type listToolsResponse struct {
	Tools []toolInfo `json:"tools"`
}

type toolInfo struct {
	Name string `json:"name"`
}

type executeRequest struct {
	Tool      string                 `json:"tool"`
	Arguments map[string]interface{} `json:"arguments"`
}

type executeResponse struct {
	Decision string                 `json:"decision"`
	Tool     string                 `json:"tool"`
	Result   map[string]interface{} `json:"result,omitempty"`
	Reason   string                 `json:"reason,omitempty"`
}

func writeJSON(w http.ResponseWriter, status int, v interface{}) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func (s *Server) handleListTools(w http.ResponseWriter, r *http.Request) {
	agent := agentFromRequest(r)
	if agent == "" {
		writeJSON(w, http.StatusUnauthorized, executeResponse{Decision: "denied", Reason: "missing X-Agent-Name header"})
		return
	}
	_, agentKnown := s.policy.GetAgentPolicy(agent)
	if !agentKnown {
		writeJSON(w, http.StatusForbidden, executeResponse{Decision: "denied", Reason: "unknown agent"})
		return
	}
	names := s.policy.AllowedTools(agent)
	tools := make([]toolInfo, 0, len(names))
	for _, n := range names {
		tools = append(tools, toolInfo{Name: n})
	}
	writeJSON(w, http.StatusOK, listToolsResponse{Tools: tools})
}

func (s *Server) handleExecuteTool(w http.ResponseWriter, r *http.Request) {
	agent := agentFromRequest(r)
	if agent == "" {
		writeJSON(w, http.StatusUnauthorized, executeResponse{Decision: "denied", Reason: "missing X-Agent-Name header"})
		return
	}

	var req executeRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeJSON(w, http.StatusBadRequest, executeResponse{Decision: "denied", Reason: "invalid request body"})
		return
	}

	allowed, reason := s.policy.IsAllowed(agent, req.Tool)
	if !allowed {
		s.auditor.Record(agent, req.Tool, "denied", reason)
		writeJSON(w, http.StatusOK, executeResponse{Decision: "denied", Tool: req.Tool, Reason: reason})
		return
	}

	toolPol, _ := s.policy.GetToolPolicy(req.Tool)

	if toolPol.ReadOnly {
		query, _ := req.Arguments["query"].(string)
		if isWriteQuery(query) {
			reason := req.Tool + " is read-only"
			s.auditor.Record(agent, req.Tool, "denied", reason)
			writeJSON(w, http.StatusOK, executeResponse{Decision: "denied", Tool: req.Tool, Reason: reason})
			return
		}
	}

	result, err := BackendCall(toolPol.BackendURL, req.Arguments)
	if err != nil {
		s.auditor.Record(agent, req.Tool, "denied", "backend error: "+err.Error())
		writeJSON(w, http.StatusBadGateway, executeResponse{Decision: "denied", Tool: req.Tool, Reason: "backend error"})
		return
	}

	s.auditor.Record(agent, req.Tool, "allowed", "policy allowed tool")
	writeJSON(w, http.StatusOK, executeResponse{Decision: "allowed", Tool: req.Tool, Result: result})
}

var writeKeywords = []string{"INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "TRUNCATE"}

func isWriteQuery(query string) bool {
	upper := strings.ToUpper(strings.TrimSpace(query))
	for _, kw := range writeKeywords {
		if strings.HasPrefix(upper, kw) {
			return true
		}
	}
	return false
}
