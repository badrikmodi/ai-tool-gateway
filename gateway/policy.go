package main

import (
	"fmt"
	"os"
	"sync"
	"time"

	"gopkg.in/yaml.v3"
)

type AgentPolicy struct {
	Allow []string `yaml:"allow"`
	Deny  []string `yaml:"deny"`
}

type ToolPolicy struct {
	BackendURL string `yaml:"backendUrl"`
	Risk       string `yaml:"risk"`
	ReadOnly   bool   `yaml:"readOnly"`
}

type PolicyDocument struct {
	Agents map[string]AgentPolicy `yaml:"agents"`
	Tools  map[string]ToolPolicy  `yaml:"tools"`
}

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
	if doc.Tools == nil {
		doc.Tools = make(map[string]ToolPolicy)
	}
	ps.doc = &doc
	ps.lastMod = info.ModTime()
	return nil
}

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

func (ps *PolicyStore) GetToolPolicy(tool string) (ToolPolicy, bool) {
	ps.mu.RLock()
	defer ps.mu.RUnlock()
	t, ok := ps.doc.Tools[tool]
	return t, ok
}

func (ps *PolicyStore) AllowedTools(agent string) []string {
	ps.mu.RLock()
	defer ps.mu.RUnlock()
	ap, ok := ps.doc.Agents[agent]
	if !ok {
		return nil
	}
	return ap.Allow
}

func (ps *PolicyStore) IsAllowed(agent, tool string) (bool, string) {
	ps.mu.RLock()
	defer ps.mu.RUnlock()

	ap, agentExists := ps.doc.Agents[agent]
	if !agentExists {
		return false, "unknown agent"
	}

	_, toolExists := ps.doc.Tools[tool]
	if !toolExists {
		return false, "unknown tool"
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
