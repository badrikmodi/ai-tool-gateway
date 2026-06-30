#!/usr/bin/env python3
"""Logs backend — fetches real pod logs via the Kubernetes API."""
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

from kubernetes import client, config as k8s_config


def load_k8s():
    try:
        k8s_config.load_incluster_config()
    except Exception:
        k8s_config.load_kube_config()


load_k8s()
v1 = client.CoreV1Api()


def fetch_pod_logs(namespace: str, pod: str, container: str | None, tail: int) -> str:
    return v1.read_namespaced_pod_log(
        name=pod,
        namespace=namespace,
        container=container or None,
        tail_lines=tail,
        timestamps=True,
    )


def list_pods(namespace: str) -> list[str]:
    pods = v1.list_namespaced_pod(namespace=namespace)
    return [p.metadata.name for p in pods.items]


class LogsHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        print(f"[logs-service] {format % args}")

    def do_POST(self):
        if self.path != "/fetch":
            self._send_json(404, {"error": "not found"})
            return

        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        try:
            req = json.loads(body) if body else {}
        except json.JSONDecodeError:
            self._send_json(400, {"error": "invalid JSON"})
            return

        namespace = req.get("namespace", "ai-system")
        pod = req.get("pod", "")
        container = req.get("container")
        tail = int(req.get("tail_lines", 50))

        # If no pod specified, list available pods and return that instead.
        if not pod:
            pods = list_pods(namespace)
            self._send_json(200, {
                "message": "no pod specified — here are available pods",
                "pods": pods,
                "namespace": namespace,
            })
            return

        try:
            logs = fetch_pod_logs(namespace, pod, container, tail)
            self._send_json(200, {
                "namespace": namespace,
                "pod": pod,
                "tail_lines": tail,
                "logs": logs,
            })
        except Exception as exc:
            print(f"[logs-service] error: {exc}")
            self._send_json(500, {"error": str(exc)})

    def _send_json(self, status: int, body: dict):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    server = HTTPServer(("0.0.0.0", 8081), LogsHandler)
    print("Logs service listening on :8081")
    server.serve_forever()
