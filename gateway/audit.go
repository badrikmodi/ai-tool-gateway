package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
)

// Auditor logs tool call decisions. Currently writes to stdout; can be
// extended to push to a logging backend without any CRD dependency.
type Auditor struct{}

func NewAuditor() *Auditor { return &Auditor{} }

func (a *Auditor) Record(agent, tool, decision, reason string) {
	fmt.Printf("audit agent=%s tool=%s decision=%s reason=%q\n", agent, tool, decision, reason)
}

// BackendCall makes an HTTP POST to the tool backend and returns the parsed response.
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
