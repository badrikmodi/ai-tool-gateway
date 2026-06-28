package v1alpha1

import (
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
)

type ToolBackend struct {
	Type string `json:"type"`
	URL  string `json:"url"`
}

type ToolConstraints struct {
	ReadOnly bool `json:"readOnly,omitempty"`
}

type ToolDefinitionSpec struct {
	Name        string          `json:"name"`
	Risk        string          `json:"risk"`
	Backend     ToolBackend     `json:"backend"`
	Constraints ToolConstraints `json:"constraints,omitempty"`
}

type ToolDefinitionStatus struct {
	Conditions []metav1.Condition `json:"conditions,omitempty" patchStrategy:"merge" patchMergeKey:"type" protobuf:"bytes,1,rep,name=conditions"`
}

// +kubebuilder:object:root=true
// +kubebuilder:subresource:status
// +kubebuilder:resource:shortName=td

type ToolDefinition struct {
	metav1.TypeMeta   `json:",inline"`
	metav1.ObjectMeta `json:"metadata,omitempty"`

	Spec   ToolDefinitionSpec   `json:"spec,omitempty"`
	Status ToolDefinitionStatus `json:"status,omitempty"`
}

// +kubebuilder:object:root=true

type ToolDefinitionList struct {
	metav1.TypeMeta `json:",inline"`
	metav1.ListMeta `json:"metadata,omitempty"`
	Items           []ToolDefinition `json:"items"`
}

func init() {
	SchemeBuilder.Register(&ToolDefinition{}, &ToolDefinitionList{})
}
