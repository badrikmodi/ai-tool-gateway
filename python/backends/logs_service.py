#!/usr/bin/env python3
"""Mock Logs Service backend."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer


class LogsHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        print(f"[logs-service] {format % args}")

    def do_POST(self):
        if self.path == "/fetch":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            try:
                req = json.loads(body) if body else {}
            except json.JSONDecodeError:
                req = {}

            namespace = req.get("namespace", "default")
            pod = req.get("pod", "unknown")

            response = {
                "logs": f"fake logs returned for pod={pod} in namespace={namespace}"
            }
            self._send_json(200, response)
        else:
            self._send_json(404, {"error": "not found"})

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
