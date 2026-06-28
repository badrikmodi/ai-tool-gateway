package v1alpha1

import (
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
)

type ToolAccessPolicySpec struct {
	AgentRef string   `json:"agentRef"`
	Allow    []string `json:"allow,omitempty"`
	Deny     []string `json:"deny,omitempty"`
}

type ToolAccessPolicyStatus struct {
	Conditions []metav1.Condition `json:"conditions,omitempty" patchStrategy:"merge" patchMergeKey:"type" protobuf:"bytes,1,rep,name=conditions"`
}

// +kubebuilder:object:root=true
// +kubebuilder:subresource:status
// +kubebuilder:resource:shortName=tap

type ToolAccessPolicy struct {
	metav1.TypeMeta   `json:",inline"`
	metav1.ObjectMeta `json:"metadata,omitempty"`

	Spec   ToolAccessPolicySpec   `json:"spec,omitempty"`
	Status ToolAccessPolicyStatus `json:"status,omitempty"`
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
