package main

import (
	"fmt"
	"os"
	"sync"
	"time"

	"gopkg.in/yaml.v3"
)

// AgentPolicy holds the allow/deny lists for a single agent.
type AgentPolicy struct {
	Allow []string `yaml:"allow"`
	Deny  []string `yaml:"deny"`
}

// PolicyDocument mirrors the ConfigMap written by the operator.
// It only contains per-agent access rules; tool metadata lives in toolRegistry.
type PolicyDocument struct {
	Agents map[string]AgentPolicy `yaml:"agents"`
}

// PolicyStore holds the current policy and reloads it from disk whenever the
// underlying file changes (kubelet updates ConfigMap volume mounts in-place).
type PolicyStore struct {
	mu       sync.RWMutex
	doc      *PolicyDocument
	filePath string
	lastMod  time.Time
}

func NewPolicyStore(filePath string) (*PolicyStore, error) {
	ps := &PolicyStore{filePath: filePath}
	if err := ps.reload(); err != nil {
		return nil, err
	}
	return ps, nil
}

func (ps *PolicyStore) reload() error {
	info, err := os.Stat(ps.filePath)
	if err != nil {
		return fmt.Errorf("stat policy file: %w", err)
	}

	ps.mu.Lock()
	defer ps.mu.Unlock()

	if info.ModTime().Equal(ps.lastMod) {
		return nil
	}

	data, err := os.ReadFile(ps.filePath)
	if err != nil {
		return fmt.Errorf("read policy file: %w", err)
	}

	var doc PolicyDocument
	if err := yaml.Unmarshal(data, &doc); err != nil {
		return fmt.Errorf("parse policy file: %w", err)
	}
	if doc.Agents == nil {
		doc.Agents = make(map[string]AgentPolicy)
	}
	ps.doc = &doc
	ps.lastMod = info.ModTime()
	return nil
}

// StartWatcher polls the policy file every interval and reloads on change.
func (ps *PolicyStore) StartWatcher(interval time.Duration) {
	go func() {
		for {
			time.Sleep(interval)
			_ = ps.reload()
		}
	}()
}

func (ps *PolicyStore) GetAgentPolicy(agent string) (AgentPolicy, bool) {
	ps.mu.RLock()
	defer ps.mu.RUnlock()
	p, ok := ps.doc.Agents[agent]
	return p, ok
}

// AllowedTools returns the list of tools this agent is permitted to call.
func (ps *PolicyStore) AllowedTools(agent string) []string {
	ps.mu.RLock()
	defer ps.mu.RUnlock()
	ap, ok := ps.doc.Agents[agent]
	if !ok {
		return nil
	}
	return ap.Allow
}

// IsAllowed returns (true, reason) if the agent may call the tool.
func (ps *PolicyStore) IsAllowed(agent, tool string) (bool, string) {
	ps.mu.RLock()
	defer ps.mu.RUnlock()

	ap, agentKnown := ps.doc.Agents[agent]
	if !agentKnown {
		return false, "unknown agent"
	}

	for _, d := range ap.Deny {
		if d == tool {
			return false, fmt.Sprintf("agent is not allowed to call %s", tool)
		}
	}
	for _, a := range ap.Allow {
		if a == tool {
			return true, "policy allowed tool"
		}
	}
	return false, fmt.Sprintf("agent is not allowed to call %s", tool)
}
