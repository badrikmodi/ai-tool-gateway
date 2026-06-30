package main

import (
	"context"
	"fmt"
	"strings"

	authv1 "k8s.io/api/authentication/v1"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/client-go/kubernetes"
)

// verifyServiceAccountToken delegates token validation to the Kubernetes
// TokenReview API. Kubernetes checks:
//   - signature (signed by the API server's key)
//   - expiry
//   - whether the ServiceAccount still exists and wasn't revoked
//
// On success it returns the bare service-account name extracted from the
// username claim (format: system:serviceaccount:<namespace>:<name>).
func verifyServiceAccountToken(ctx context.Context, cs *kubernetes.Clientset, token string) (string, error) {
	if cs == nil {
		return "", fmt.Errorf("kubernetes client not initialised")
	}

	review := &authv1.TokenReview{
		Spec: authv1.TokenReviewSpec{Token: token},
	}
	result, err := cs.AuthenticationV1().TokenReviews().Create(ctx, review, metav1.CreateOptions{})
	if err != nil {
		return "", fmt.Errorf("tokenreview failed: %w", err)
	}
	if !result.Status.Authenticated {
		msg := result.Status.Error
		if msg == "" {
			msg = "not authenticated"
		}
		return "", fmt.Errorf("token rejected: %s", msg)
	}

	// Username is always "system:serviceaccount:<namespace>:<name>" for SA tokens.
	parts := strings.SplitN(result.Status.User.Username, ":", 4)
	if len(parts) != 4 || parts[0] != "system" || parts[1] != "serviceaccount" {
		return "", fmt.Errorf("unexpected username format: %s", result.Status.User.Username)
	}
	return parts[3], nil // return just the service-account name
}
