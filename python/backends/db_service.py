#!/usr/bin/env python3
"""Database backend — runs real SQL against PostgreSQL."""
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

import psycopg2
import psycopg2.extras

DB_DSN = os.environ.get(
    "DATABASE_URL",
    "postgresql://gateway:gateway123@postgres.ai-system.svc.cluster.local:5432/gateway",
)

WRITE_KEYWORDS = {"INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "TRUNCATE"}


def is_write_query(query: str) -> bool:
    first = query.strip().upper().split()[0] if query.strip() else ""
    return first in WRITE_KEYWORDS


def run_query(query: str) -> list[dict]:
    conn = psycopg2.connect(DB_DSN)
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query)
            rows = cur.fetchall()
            return [dict(r) for r in rows]
    finally:
        conn.close()


class DBHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        print(f"[db-service] {format % args}")

    def do_POST(self):
        if self.path != "/query":
            self._send_json(404, {"error": "not found"})
            return

        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        try:
            req = json.loads(body) if body else {}
        except json.JSONDecodeError:
            self._send_json(400, {"error": "invalid JSON"})
            return

        query = req.get("query", "").strip()
        if not query:
            self._send_json(400, {"error": "missing query"})
            return

        if is_write_query(query):
            self._send_json(400, {"error": "write queries are not allowed"})
            return

        try:
            rows = run_query(query)
            self._send_json(200, {"rows": rows, "count": len(rows)})
        except Exception as exc:
            print(f"[db-service] query error: {exc}")
            self._send_json(500, {"error": str(exc)})

    def _send_json(self, status: int, body: dict):
        data = json.dumps(body, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    server = HTTPServer(("0.0.0.0", 8082), DBHandler)
    print(f"DB service listening on :8082, connecting to {DB_DSN}")
    server.serve_forever()
