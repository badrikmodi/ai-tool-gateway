package controller

import (
	"context"

	"k8s.io/apimachinery/pkg/runtime"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"

	aiv1alpha1 "github.com/ai-security-dev/ai-tool-gateway/api/v1alpha1"
)

// ToolDefinitionReconciler is intentionally minimal; policy aggregation is
// handled by PolicyReconciler which watches ToolDefinition via enqueueAll.
type ToolDefinitionReconciler struct {
	client.Client
	Scheme *runtime.Scheme
}

func (r *ToolDefinitionReconciler) Reconcile(_ context.Context, _ ctrl.Request) (ctrl.Result, error) {
	return ctrl.Result{}, nil
}

func (r *ToolDefinitionReconciler) SetupWithManager(mgr ctrl.Manager) error {
	return ctrl.NewControllerManagedBy(mgr).
		For(&aiv1alpha1.ToolDefinition{}).
		Complete(r)
}
