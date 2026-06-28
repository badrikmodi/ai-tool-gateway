#!/usr/bin/env python3
"""Mock Database Service backend."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

WRITE_KEYWORDS = {"INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "TRUNCATE"}


def is_write_query(query: str) -> bool:
    return query.strip().upper().split()[0] in WRITE_KEYWORDS if query.strip() else False


class DBHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        print(f"[db-service] {format % args}")

    def do_POST(self):
        if self.path == "/query":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            try:
                req = json.loads(body) if body else {}
            except json.JSONDecodeError:
                req = {}

            query = req.get("query", "")
            if is_write_query(query):
                self._send_json(400, {"error": "write queries are not allowed"})
                return

            response = {
                "rows": [
                    {"id": 1, "name": "example"},
                    {"id": 2, "name": "test"},
                ]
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
    server = HTTPServer(("0.0.0.0", 8082), DBHandler)
    print("DB service listening on :8082")
    server.serve_forever()
