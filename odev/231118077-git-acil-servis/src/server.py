#!/usr/bin/env python3
"""Arayüzü sunan ve /api/route uç noktasını açan küçük HTTP sunucusu (bağımlılık yok).

Kullanım: python3 src/server.py  →  http://localhost:8000
"""

import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from router import CATALOG, route

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
PUBLIC_FIELDS = ("clip_id", "category", "title", "script", "steps", "warning", "video")


def load_env(path: Path) -> None:
    """.env varsa basitçe okur (python-dotenv bağımlılığı olmadan)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)

    def _json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/api/route":
            return self._json(404, {"error": "bulunamadı"})
        length = min(int(self.headers.get("Content-Length", 0)), 4096)
        try:
            query = json.loads(self.rfile.read(length) or b"{}").get("query", "")
        except json.JSONDecodeError:
            return self._json(400, {"error": "geçersiz JSON"})
        decision = route(str(query))
        clip = {k: v for k, v in CATALOG[decision["clip_id"]].items() if k in PUBLIC_FIELDS}
        self._json(200, {"decision": decision, "clip": clip})


if __name__ == "__main__":
    load_env(Path(__file__).resolve().parent.parent / ".env")
    port = int(os.getenv("PORT", "8000"))
    print(f"Git Acil Servis → http://localhost:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
