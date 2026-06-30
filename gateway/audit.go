package main

import "fmt"

// Auditor logs every tool decision to stdout.
// Extend here to push to a logging backend, metrics, or SIEM.
type Auditor struct{}

func NewAuditor() *Auditor { return &Auditor{} }

func (a *Auditor) Record(agent, tool, decision, reason string) {
	fmt.Printf("audit agent=%s tool=%s decision=%s reason=%q\n", agent, tool, decision, reason)
}
