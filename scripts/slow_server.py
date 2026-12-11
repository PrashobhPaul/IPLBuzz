#!/usr/bin/env python3
"""Static file server that behaves like a bad mobile connection.

Serves the repo the way GitHub Pages does (gzip for text), but adds latency to every request and
shares one bandwidth budget across all connections, so the page, its scripts and its service
worker are all slowed together. Used by scripts/perf_check.py.

    python scripts/slow_server.py --port 8010 --kbps 400 --latency 400
"""
import argparse, gzip, mimetypes, os, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXT = (".html", ".js", ".css", ".json", ".csv", ".svg", ".txt", ".xml", ".webmanifest")
mimetypes.add_type("text/csv", ".csv"); mimetypes.add_type("font/woff2", ".woff2"); mimetypes.add_type("image/webp", ".webp")


class Budget:
    """One shared pipe: `kbps` kilobits per second for everything being sent."""
    def __init__(self, kbps):
        self.rate = kbps * 1000 / 8.0 if kbps else 0
        self.lock = threading.Lock(); self.next_free = time.monotonic()

    def wait_for(self, nbytes):
        if not self.rate:
            return
        with self.lock:
            now = time.monotonic()
            start = max(now, self.next_free)
            self.next_free = start + nbytes / self.rate
            delay = self.next_free - now
        if delay > 0:
            time.sleep(delay)


def make_handler(budget, latency_ms):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def do_GET(self):
            path = self.path.split("?", 1)[0].split("#", 1)[0]
            rel = os.path.normpath(path.lstrip("/")) if path != "/" else "index.html"
            full = os.path.join(ROOT, rel)
            if os.path.isdir(full):
                full = os.path.join(full, "index.html")
            if rel.startswith("..") or not os.path.isfile(full):
                time.sleep(latency_ms / 1000.0)
                self.send_response(404); self.send_header("Content-Length", "0"); self.end_headers(); return
            st = os.stat(full)
            etag = '"%x-%x"' % (int(st.st_mtime), st.st_size)
            if self.headers.get("If-None-Match") == etag:        # unchanged: headers only, as GitHub Pages answers
                time.sleep(latency_ms / 1000.0)
                self.send_response(304); self.send_header("ETag", etag); self.send_header("Content-Length", "0"); self.end_headers(); return
            with open(full, "rb") as f:
                body = f.read()
            zipped = full.endswith(TEXT) and "gzip" in self.headers.get("Accept-Encoding", "")
            if zipped:
                body = gzip.compress(body, 6)
            time.sleep(latency_ms / 1000.0)
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(full)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "max-age=600")      # what GitHub Pages sends
            self.send_header("ETag", etag)
            if zipped:
                self.send_header("Content-Encoding", "gzip")
            self.end_headers()
            try:
                for i in range(0, len(body), 2048):
                    chunk = body[i:i + 2048]
                    budget.wait_for(len(chunk))
                    self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass
    return Handler


def serve(port, kbps, latency_ms):
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(Budget(kbps), latency_ms))
    srv.daemon_threads = True
    return srv


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8010); ap.add_argument("--kbps", type=int, default=400)
    ap.add_argument("--latency", type=int, default=400)
    a = ap.parse_args()
    serve(a.port, a.kbps, a.latency).serve_forever()
