package v1alpha1

import metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"

// ToolAccessPolicySpec defines which tools an agent is allowed or denied.
type ToolAccessPolicySpec struct {
	// AgentRef is the agent name (matches X-Agent-Name header / service account).
	AgentRef string `json:"agentRef"`
	// Allow lists tool names this agent may call.
	Allow []string `json:"allow,omitempty"`
	// Deny lists tool names this agent is explicitly blocked from calling.
	Deny []string `json:"deny,omitempty"`
}

// +kubebuilder:object:root=true
// +kubebuilder:resource:shortName=tap
// +kubebuilder:printcolumn:name="Agent",type=string,JSONPath=`.spec.agentRef`

type ToolAccessPolicy struct {
	metav1.TypeMeta   `json:",inline"`
	metav1.ObjectMeta `json:"metadata,omitempty"`
	Spec              ToolAccessPolicySpec `json:"spec,omitempty"`
}

// +kubebuilder:object:root=true

type ToolAccessPolicyList struct {
	metav1.TypeMeta `json:",inline"`
	metav1.ListMeta `json:"metadata,omitempty"`
	Items           []ToolAccessPolicy `json:"items"`
}

func init() {
	SchemeBuilder.Register(&ToolAccessPolicy{}, &ToolAccessPolicyList{})
}
