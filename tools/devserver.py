#!/usr/bin/env python3
"""Dev-time: serves ./public as Vercel does (vercel.json: cleanUrls, the /library redirect, the rewrites to the lookup and the
search, and both functions), for the browser checks of the front door (release of 8 Dec 2026).

    python3 tools/devserver.py [port]      # default 8765; ctrl-c to stop
"""
import importlib.util
import json
import mimetypes
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
PUB = ROOT / "public"
mimetypes.add_type("image/avif", ".avif")
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("font/woff2", ".woff2")


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_fn", ROOT / "api" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


LOOKUP, SEARCH = load("lookup"), load("search")
REDIRECTS = {r["source"]: r["destination"] for r in json.loads((ROOT / "vercel.json").read_text())["redirects"]
             if not r.get("has")}


def static_for(path: str):
    p = PUB / unquote(path).lstrip("/")
    for c in (p, p.with_name(p.name + ".html"), p / "index.html"):
        if c.is_file():
            return c
    return None


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, status, headers, body, with_body=True):
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if with_body:
            self.wfile.write(body)

    def handle_get(self, with_body):
        u = urlsplit(self.path)
        if u.path in REDIRECTS:
            return self.send(308, {"Location": REDIRECTS[u.path]}, b"", with_body)
        if u.path in ("/search", "/search.json"):
            return self.send(*SEARCH.respond(self.path), with_body=with_body)
        if u.path == "/lookup":
            return self.send(*LOOKUP.answer(self.path), with_body=with_body)
        f = static_for(u.path)
        if f:
            ctype = mimetypes.guess_type(str(f))[0] or "application/octet-stream"
            if f.suffix in (".html", ".txt", ".json", ".xml", ".jsonl"):
                ctype += "; charset=utf-8"
            return self.send(200, {"Content-Type": ctype}, f.read_bytes(), with_body)
        if u.path.startswith("/r/"):
            q = "missing=1&id=" + u.path[3:] + ("&" + u.query if u.query else "")
            return self.send(*LOOKUP.answer(u.path + "?" + q), with_body=with_body)
        nf = PUB / "404.html"
        return self.send(404, {"Content-Type": "text/html; charset=utf-8"}, nf.read_bytes(), with_body)

    def do_GET(self):  # noqa: N802
        self.handle_get(True)

    def do_HEAD(self):  # noqa: N802
        self.handle_get(False)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
