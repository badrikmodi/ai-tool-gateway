package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"strings"
)

// mcpInitialize handles the MCP handshake — client announces itself,
// server returns its capabilities.
func (s *Server) mcpInitialize(w http.ResponseWriter, req RPCRequest) {
	result := InitializeResult{
		ProtocolVersion: "2024-11-05",
		ServerInfo: ServerInfo{
			Name:    "ai-tool-gateway",
			Version: "1.0.0",
		},
		Capabilities: map[string]any{
			"tools": map[string]any{},
		},
	}
	writeRPC(w, RPCResponse{JSONRPC: "2.0", ID: req.ID, Result: result})
}

// mcpToolsList handles tools/list — returns the tools this agent is allowed
// to call, each with a JSON Schema describing its input arguments.
func (s *Server) mcpToolsList(w http.ResponseWriter, req RPCRequest, agent string) {
	if agent == "" {
		writeRPC(w, rpcDenied(req.ID, "missing or invalid credentials"))
		return
	}
	if _, known := s.policy.GetAgentPolicy(agent); !known {
		writeRPC(w, rpcDenied(req.ID, "unknown agent"))
		return
	}

	var tools []MCPTool
	for _, name := range s.policy.AllowedTools(agent) {
		def, ok := toolRegistry[name]
		if !ok {
			continue
		}
		tools = append(tools, MCPTool{
			Name:        name,
			Description: def.Description,
			InputSchema: def.InputSchema,
		})
	}
	if tools == nil {
		tools = []MCPTool{}
	}

	writeRPC(w, RPCResponse{
		JSONRPC: "2.0", ID: req.ID,
		Result: ToolsListResult{Tools: tools},
	})
}

// mcpToolsCall handles tools/call — enforces policy, executes the tool,
// and returns a content array.
func (s *Server) mcpToolsCall(w http.ResponseWriter, req RPCRequest, agent string) {
	if agent == "" {
		writeRPC(w, rpcDenied(req.ID, "missing or invalid credentials"))
		return
	}

	var params ToolsCallParams
	if err := json.Unmarshal(req.Params, &params); err != nil {
		writeRPC(w, RPCResponse{
			JSONRPC: "2.0", ID: req.ID,
			Error: &RPCError{Code: codeInvalidParams, Message: "invalid params: " + err.Error()},
		})
		return
	}

	// 1. Tool must exist in the registry.
	toolDef, toolKnown := toolRegistry[params.Name]
	if !toolKnown {
		s.auditor.Record(agent, params.Name, "denied", "unknown tool")
		writeRPC(w, rpcToolError(req.ID, "unknown tool: "+params.Name))
		return
	}

	// 2. Agent must be allowed by policy.
	allowed, reason := s.policy.IsAllowed(agent, params.Name)
	if !allowed {
		s.auditor.Record(agent, params.Name, "denied", reason)
		writeRPC(w, rpcToolError(req.ID, reason))
		return
	}

	// 3. Enforce read-only constraint.
	if toolDef.ReadOnly {
		if query, _ := params.Arguments["query"].(string); isWriteQuery(query) {
			reason := params.Name + " is read-only"
			s.auditor.Record(agent, params.Name, "denied", reason)
			writeRPC(w, rpcToolError(req.ID, reason))
			return
		}
	}

	// 4. Execute the tool directly.
	result, err := toolDef.Execute(params.Arguments)
	if err != nil {
		s.auditor.Record(agent, params.Name, "denied", "execution error: "+err.Error())
		writeRPC(w, rpcToolError(req.ID, err.Error()))
		return
	}

	s.auditor.Record(agent, params.Name, "allowed", "policy allowed tool")

	// Encode the result map as pretty JSON text for the content item.
	text, _ := json.MarshalIndent(result, "", "  ")
	writeRPC(w, RPCResponse{
		JSONRPC: "2.0", ID: req.ID,
		Result: ToolsCallResult{
			Content: []ContentItem{{Type: "text", Text: string(text)}},
		},
	})
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

func rpcDenied(id any, reason string) RPCResponse {
	return RPCResponse{
		JSONRPC: "2.0", ID: id,
		Error: &RPCError{Code: -32603, Message: reason},
	}
}

func rpcToolError(id any, reason string) RPCResponse {
	return RPCResponse{
		JSONRPC: "2.0", ID: id,
		Result: ToolsCallResult{
			Content: []ContentItem{{Type: "text", Text: fmt.Sprintf("denied: %s", reason)}},
			IsError: true,
		},
	}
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
