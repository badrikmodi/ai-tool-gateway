package main

// ToolDef describes a tool the gateway knows how to route.
// These are owned by the gateway, not by any CRD.
type ToolDef struct {
	BackendURL string
	ReadOnly   bool // if true, write SQL keywords are rejected before forwarding
}

// toolRegistry is the gateway's internal catalog of known tools.
// Add new tools here; no CRD change required.
var toolRegistry = map[string]ToolDef{
	"logs.fetch": {
		BackendURL: envOrDefaultStatic("LOGS_BACKEND_URL", "http://logs-service.ai-system.svc.cluster.local/fetch"),
	},
	"database.query": {
		BackendURL: envOrDefaultStatic("DB_BACKEND_URL", "http://db-service.ai-system.svc.cluster.local/query"),
		ReadOnly:   true,
	},
}

func envOrDefaultStatic(key, def string) string {
	// Called at package init time; just wraps envOrDefault.
	return envOrDefault(key, def)
}
