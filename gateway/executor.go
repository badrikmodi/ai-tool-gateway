package main

import (
	"context"
	"fmt"
	"os"
	"strings"
	"time"

	"github.com/jackc/pgx/v5"
	corev1 "k8s.io/api/core/v1"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/client-go/kubernetes"
	"k8s.io/client-go/rest"
	"k8s.io/client-go/tools/clientcmd"
)

// ToolExecutor is a function that runs a tool and returns a result.
type ToolExecutor func(args map[string]interface{}) (map[string]interface{}, error)

// ToolDef describes a tool the gateway owns end-to-end.
// Description and InputSchema are surfaced to MCP clients via tools/list.
type ToolDef struct {
	Description string
	InputSchema map[string]any
	ReadOnly    bool
	Execute     ToolExecutor
}

var (
	k8sClient *kubernetes.Clientset
	dbURL     string
)

func initClients() {
	// Kubernetes client
	cfg, err := rest.InClusterConfig()
	if err != nil {
		kubeconfig := os.Getenv("KUBECONFIG")
		if kubeconfig == "" {
			kubeconfig = os.Getenv("HOME") + "/.kube/config"
		}
		cfg, err = clientcmd.BuildConfigFromFlags("", kubeconfig)
		if err != nil {
			fmt.Fprintf(os.Stderr, "k8s config unavailable: %v — logs.fetch will not work\n", err)
		}
	}
	if cfg != nil {
		k8sClient, _ = kubernetes.NewForConfig(cfg)
	}

	// PostgreSQL DSN
	dbURL = envOrDefault("DATABASE_URL",
		"postgresql://gateway:gateway123@postgres.ai-system.svc.cluster.local:5432/gateway")
}

// toolRegistry is the gateway's built-in tool catalog.
// Each tool owns its own execution logic — no backend hop needed.
var toolRegistry map[string]ToolDef

func buildToolRegistry() map[string]ToolDef {
	return map[string]ToolDef{
		"logs.fetch": {
			Description: "Fetch recent log lines from a Kubernetes pod. Omit pod to list available pods.",
			InputSchema: map[string]any{
				"type": "object",
				"properties": map[string]any{
					"namespace":  map[string]any{"type": "string", "description": "Kubernetes namespace", "default": "ai-system"},
					"pod":        map[string]any{"type": "string", "description": "Pod name (omit to list pods)"},
					"container":  map[string]any{"type": "string", "description": "Container name (optional)"},
					"tail_lines": map[string]any{"type": "integer", "description": "Number of log lines to return", "default": 50},
				},
			},
			Execute: executeFetchLogs,
		},
		"database.query": {
			Description: "Run a read-only SQL SELECT query against the gateway database.",
			InputSchema: map[string]any{
				"type": "object",
				"properties": map[string]any{
					"query": map[string]any{"type": "string", "description": "SQL SELECT statement"},
				},
				"required": []string{"query"},
			},
			ReadOnly: true,
			Execute:  executeDBQuery,
		},
	}
}

// ---------------------------------------------------------------------------
// logs.fetch — calls Kubernetes API directly
// ---------------------------------------------------------------------------

func executeFetchLogs(args map[string]interface{}) (map[string]interface{}, error) {
	if k8sClient == nil {
		return nil, fmt.Errorf("kubernetes client not available")
	}

	namespace, _ := args["namespace"].(string)
	if namespace == "" {
		namespace = "ai-system"
	}
	pod, _ := args["pod"].(string)
	tailLines := int64(50)
	if v, ok := args["tail_lines"]; ok {
		switch n := v.(type) {
		case float64:
			tailLines = int64(n)
		case int64:
			tailLines = n
		}
	}

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()

	// No pod specified — list pods in the namespace.
	if pod == "" {
		podList, err := k8sClient.CoreV1().Pods(namespace).List(ctx, metav1.ListOptions{})
		if err != nil {
			return nil, fmt.Errorf("list pods: %w", err)
		}
		names := make([]string, 0, len(podList.Items))
		for _, p := range podList.Items {
			names = append(names, p.Name)
		}
		return map[string]interface{}{
			"message":   "no pod specified — available pods listed",
			"namespace": namespace,
			"pods":      names,
		}, nil
	}

	// Fetch logs for the specified pod.
	req := k8sClient.CoreV1().Pods(namespace).GetLogs(pod, &corev1.PodLogOptions{
		TailLines:  &tailLines,
		Timestamps: true,
	})
	result, err := req.DoRaw(ctx)
	if err != nil {
		return nil, fmt.Errorf("fetch logs for %s/%s: %w", namespace, pod, err)
	}
	lines := strings.Split(strings.TrimSpace(string(result)), "\n")
	return map[string]interface{}{
		"namespace":  namespace,
		"pod":        pod,
		"tail_lines": tailLines,
		"lines":      len(lines),
		"logs":       string(result),
	}, nil
}

// ---------------------------------------------------------------------------
// database.query — connects to PostgreSQL directly
// ---------------------------------------------------------------------------

func executeDBQuery(args map[string]interface{}) (map[string]interface{}, error) {
	query, _ := args["query"].(string)
	if query == "" {
		return nil, fmt.Errorf("missing query argument")
	}

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()

	conn, err := pgx.Connect(ctx, dbURL)
	if err != nil {
		return nil, fmt.Errorf("connect to database: %w", err)
	}
	defer conn.Close(ctx)

	rows, err := conn.Query(ctx, query)
	if err != nil {
		return nil, fmt.Errorf("query error: %w", err)
	}
	defer rows.Close()

	fields := rows.FieldDescriptions()
	colNames := make([]string, len(fields))
	for i, f := range fields {
		colNames[i] = string(f.Name)
	}

	var results []map[string]interface{}
	for rows.Next() {
		vals, err := rows.Values()
		if err != nil {
			return nil, err
		}
		row := make(map[string]interface{}, len(colNames))
		for i, col := range colNames {
			row[col] = vals[i]
		}
		results = append(results, row)
	}
	if results == nil {
		results = []map[string]interface{}{}
	}

	return map[string]interface{}{
		"rows":  results,
		"count": len(results),
	}, nil
}
