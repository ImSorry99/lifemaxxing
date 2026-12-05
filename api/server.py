#!/usr/bin/env python3
"""LifemaXXing Waitlist-API — nur stdlib, kein pip.
POST /submit  {email, wearable} -> speichert in SQLite
GET  /count   -> {count: N}
GET  /health  -> ok
"""
import json
import os
import re
import sqlite3
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR", "/app/data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB = DATA_DIR / "waitlist.db"

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def init_db():
    con = sqlite3.connect(DB)
    con.execute(
        """CREATE TABLE IF NOT EXISTS waitlist (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            wearable TEXT,
            created_at TEXT NOT NULL
        )"""
    )
    con.commit()
    con.close()


class Handler(BaseHTTPRequestHandler):
    def _json(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        if self.path == "/health":
            return self._json(200, {"ok": True})
        if self.path == "/count":
            con = sqlite3.connect(DB)
            n = con.execute("SELECT COUNT(*) FROM waitlist").fetchone()[0]
            con.close()
            return self._json(200, {"count": n})
        return self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/submit":
            return self._json(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return self._json(400, {"error": "invalid json"})

        email = (data.get("email") or "").strip().lower()
        wearable = (data.get("wearable") or "").strip()[:60]
        if not EMAIL_RE.match(email):
            return self._json(400, {"error": "invalid email"})

        con = sqlite3.connect(DB)
        try:
            con.execute(
                "INSERT INTO waitlist (email, wearable, created_at) VALUES (?, ?, ?)",
                (email, wearable, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
            )
            con.commit()
            return self._json(201, {"ok": True})
        except sqlite3.IntegrityError:
            return self._json(200, {"ok": True, "duplicate": True})
        finally:
            con.close()

    def log_message(self, fmt, *args):
        print(f"[{time.strftime('%H:%M:%S')}] {self.address_string()} {fmt % args}", flush=True)


if __name__ == "__main__":
    init_db()
    srv = ThreadingHTTPServer(("0.0.0.0", 8000), Handler)
    print("waitlist-api listening on :8000", flush=True)
    srv.serve_forever()
