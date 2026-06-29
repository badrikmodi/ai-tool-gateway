package controller

import (
	"context"
	"fmt"

	aiv1alpha1 "github.com/ai-security-dev/ai-tool-gateway/api/v1alpha1"
	corev1 "k8s.io/api/core/v1"
	"k8s.io/apimachinery/pkg/api/errors"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/runtime"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/log"
	"gopkg.in/yaml.v3"
)

const (
	policyConfigMapName = "ai-tool-gateway-policy"
	targetNamespace     = "ai-system"
)

// PolicyDocument is the minimal structure written into the ConfigMap.
// It only contains per-agent allow/deny lists. Tool backend details live
// inside the gateway itself.
type PolicyDocument struct {
	Agents map[string]AgentPolicy `yaml:"agents"`
}

type AgentPolicy struct {
	Allow []string `yaml:"allow"`
	Deny  []string `yaml:"deny"`
}

// PolicyReconciler watches ToolAccessPolicy CRs and reconciles them into a
// single ConfigMap consumed by the Tool Gateway.
//
// +kubebuilder:rbac:groups=ai.ai.security.dev,resources=toolaccesspolicies,verbs=get;list;watch
// +kubebuilder:rbac:groups="",resources=configmaps,verbs=get;list;watch;create;update;patch;delete
type PolicyReconciler struct {
	client.Client
	Scheme *runtime.Scheme
}

func (r *PolicyReconciler) Reconcile(ctx context.Context, req ctrl.Request) (ctrl.Result, error) {
	logger := log.FromContext(ctx)
	logger.Info("Reconciling policy", "trigger", req.NamespacedName)

	var policyList aiv1alpha1.ToolAccessPolicyList
	if err := r.List(ctx, &policyList, client.InNamespace(targetNamespace)); err != nil {
		return ctrl.Result{}, fmt.Errorf("list ToolAccessPolicies: %w", err)
	}

	doc := PolicyDocument{Agents: make(map[string]AgentPolicy)}
	for _, tap := range policyList.Items {
		allow := tap.Spec.Allow
		if allow == nil {
			allow = []string{}
		}
		deny := tap.Spec.Deny
		if deny == nil {
			deny = []string{}
		}
		doc.Agents[tap.Spec.AgentRef] = AgentPolicy{Allow: allow, Deny: deny}
	}

	data, err := yaml.Marshal(doc)
	if err != nil {
		return ctrl.Result{}, fmt.Errorf("marshal policy: %w", err)
	}

	cm := &corev1.ConfigMap{}
	err = r.Get(ctx, client.ObjectKey{Name: policyConfigMapName, Namespace: targetNamespace}, cm)
	if errors.IsNotFound(err) {
		cm = &corev1.ConfigMap{
			ObjectMeta: metav1.ObjectMeta{
				Name:      policyConfigMapName,
				Namespace: targetNamespace,
			},
			Data: map[string]string{"policy.yaml": string(data)},
		}
		if createErr := r.Create(ctx, cm); createErr != nil {
			return ctrl.Result{}, fmt.Errorf("create configmap: %w", createErr)
		}
		logger.Info("Created policy ConfigMap")
		return ctrl.Result{}, nil
	}
	if err != nil {
		return ctrl.Result{}, err
	}

	cm.Data = map[string]string{"policy.yaml": string(data)}
	if updateErr := r.Update(ctx, cm); updateErr != nil {
		return ctrl.Result{}, fmt.Errorf("update configmap: %w", updateErr)
	}
	logger.Info("Updated policy ConfigMap")
	return ctrl.Result{}, nil
}

func (r *PolicyReconciler) SetupWithManager(mgr ctrl.Manager) error {
	return ctrl.NewControllerManagedBy(mgr).
		Named("policy-reconciler").
		For(&aiv1alpha1.ToolAccessPolicy{}).
		Complete(r)
}
