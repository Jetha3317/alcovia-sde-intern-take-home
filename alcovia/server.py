import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .service import handle
from .store import Store

ROOT = Path(__file__).resolve().parent.parent


def make_handler(store):
    class Handler(BaseHTTPRequestHandler):
        def _run(self, method):
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(min(n, 1024 * 1024)) if n else b""
            status, payload = handle(store, method, self.path, raw)
            out = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def do_GET(self):
            self._run("GET")

        def do_POST(self):
            self._run("POST")

        def do_PUT(self):
            self._run("PUT")

        def do_DELETE(self):
            self._run("DELETE")

        def log_message(self, *a):
            pass

    return Handler


def make_server(store, host="127.0.0.1", port=8000):
    return ThreadingHTTPServer((host, port), make_handler(store))


def main():
    store = Store(ROOT / "data", ROOT / "actions_log.jsonl")
    host, port = os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8000"))
    print(f"Alcovia tools listening on http://{host}:{port}  (GET /tools, POST /tools/<name>, POST /reset)")
    make_server(store, host, port).serve_forever()
