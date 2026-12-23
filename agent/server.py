"""One-process preview for the local machine. No static directory listing or chat logs."""

from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import re
import secrets

from .runtime import ROOT, turn


def make_server(port=0, ranker=None):
    sessions = OrderedDict()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send_data(self, code, data, mime="application/json"):
            if mime == "application/json":
                data = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
            )
            self.end_headers()
            self.wfile.write(data)

        def allowed(self):
            addr = "127.0.0.1:" + str(self.server.server_port)
            return (
                self.headers.get("Host") == addr
                and self.headers.get("Origin", "http://" + addr) == "http://" + addr
            )

        def do_GET(self):
            if not self.allowed():
                return self.send_data(403, {})
            if self.path in ("/", "/index.html"):
                return self.send_data(200, (ROOT / "demo/index.html").read_bytes(), "text/html")
            if self.path == "/api/health":
                return self.send_data(
                    200, {"mode": "loopback" if ranker else "offline", "delivery": "simulated"}
                )
            self.send_data(404, {})

        def do_POST(self):
            if not self.allowed() or self.headers.get_content_type() != "application/json":
                return self.send_data(403, {})
            if self.path != "/api/chat":
                return self.send_data(404, {})
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if not 0 < n <= 8192:
                    raise ValueError()
                d = json.loads(self.rfile.read(n))
                text = d["query"]
                if not isinstance(text, str) or not 0 < len(text.strip()) <= 600:
                    raise ValueError()
                sid = d.get("session", "")
                if sid and sid not in sessions:
                    return self.send_data(409, {"error": "会话已过期，请重开。"})
                sid = sid or secrets.token_urlsafe(18)
                entry = sessions.get(sid, {})
                request_id = d.get("request_id", "")
                if not isinstance(request_id, str) or not re.fullmatch(
                    r"[A-Za-z0-9_-]{0,48}", request_id
                ):
                    raise ValueError()
                if request_id and request_id == entry.get("id"):
                    if d != entry["input"]:
                        return self.send_data(409, {"error": "重复请求编号对应了不同输入。"})
                    return self.send_data(200, entry["output"])
                result = turn(
                    text,
                    entry.get("state"),
                    d.get("channel", "enterprise"),
                    d.get("failure", ""),
                    ranker,
                )
                response = {**result, "session": sid}
                sessions[sid] = {
                    "id": request_id,
                    "input": d,
                    "output": response,
                    "state": result["state"],
                }
                sessions.move_to_end(sid)
                if len(sessions) > 64:
                    sessions.popitem(last=False)
                self.send_data(200, response)
            except (ValueError, KeyError, TypeError, RecursionError):
                self.send_data(400, {"error": "请检查输入、渠道和会话。"})

    return HTTPServer(("127.0.0.1", port), Handler)


def serve(port, ranker):
    with make_server(port, ranker) as server:
        print(f"请在本机打开 http://127.0.0.1:{server.server_port}  ·  Ctrl+C 结束", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
