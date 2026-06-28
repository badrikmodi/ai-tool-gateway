package v1alpha1

import (
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
)

type ToolExecutionSpec struct {
	Agent     string `json:"agent"`
	Tool      string `json:"tool"`
	Decision  string `json:"decision"`
	Reason    string `json:"reason,omitempty"`
	Timestamp string `json:"timestamp"`
}

// +kubebuilder:object:root=true
// +kubebuilder:resource:shortName=te
// +kubebuilder:printcolumn:name="Agent",type=string,JSONPath=`.spec.agent`
// +kubebuilder:printcolumn:name="Tool",type=string,JSONPath=`.spec.tool`
// +kubebuilder:printcolumn:name="Decision",type=string,JSONPath=`.spec.decision`

type ToolExecution struct {
	metav1.TypeMeta   `json:",inline"`
	metav1.ObjectMeta `json:"metadata,omitempty"`

	Spec ToolExecutionSpec `json:"spec,omitempty"`
}

// +kubebuilder:object:root=true

type ToolExecutionList struct {
	metav1.TypeMeta `json:",inline"`
	metav1.ListMeta `json:"metadata,omitempty"`
	Items           []ToolExecution `json:"items"`
}

func init() {
	SchemeBuilder.Register(&ToolExecution{}, &ToolExecutionList{})
}
