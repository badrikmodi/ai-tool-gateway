package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"time"

	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"k8s.io/client-go/dynamic"
)

var toolExecutionGVR = schema.GroupVersionResource{
	Group:    "ai.ai.security.dev",
	Version:  "v1alpha1",
	Resource: "toolexecutions",
}

type Auditor struct {
	dynClient dynamic.Interface
	namespace string
	enabled   bool
}

func NewAuditor(dynClient dynamic.Interface, namespace string) *Auditor {
	return &Auditor{
		dynClient: dynClient,
		namespace: namespace,
		enabled:   dynClient != nil,
	}
}

func (a *Auditor) Record(agent, tool, decision, reason string) {
	if !a.enabled {
		return
	}
	go func() {
		obj := &unstructured.Unstructured{
			Object: map[string]interface{}{
				"apiVersion": "ai.ai.security.dev/v1alpha1",
				"kind":       "ToolExecution",
				"metadata": map[string]interface{}{
					"generateName": "tool-exec-",
					"namespace":    a.namespace,
				},
				"spec": map[string]interface{}{
					"agent":     agent,
					"tool":      tool,
					"decision":  decision,
					"reason":    reason,
					"timestamp": time.Now().UTC().Format(time.RFC3339),
				},
			},
		}
		ctx := context.Background()
		_, err := a.dynClient.Resource(toolExecutionGVR).Namespace(a.namespace).Create(
			ctx, obj, metav1.CreateOptions{},
		)
		if err != nil {
			fmt.Printf("audit record error: %v\n", err)
		}
	}()
}

// BackendCall makes an HTTP POST to the tool backend and returns the response body.
func BackendCall(backendURL string, payload interface{}) (map[string]interface{}, error) {
	body, err := json.Marshal(payload)
	if err != nil {
		return nil, err
	}
	resp, err := http.Post(backendURL, "application/json", bytes.NewReader(body))
	if err != nil {
		return nil, fmt.Errorf("backend call failed: %w", err)
	}
	defer resp.Body.Close()
	var result map[string]interface{}
	if err := json.NewDecoder(resp.Body).Decode(&result); err != nil {
		return nil, fmt.Errorf("decode backend response: %w", err)
	}
	return result, nil
}
