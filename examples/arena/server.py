"""Minimal HTTP server for the Dragon Warriors Arena multi-node demo."""
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import socket
import threading
import time
from urllib.parse import parse_qs, urlparse

APP_DIR = Path(__file__).resolve().parent
HTML = (APP_DIR / "index.html").read_bytes()
NODE = os.environ.get("NODE_NAME", socket.gethostname())
POD = os.environ.get("POD_NAME", socket.gethostname())
POD_IP = os.environ.get("POD_IP", "unknown")
CPUS = os.cpu_count() or 1
STARTED = time.monotonic()
LOCK = threading.Lock()
HITS = 0


def count_primes(limit=200_000):
    count = 1  # prime 2
    for n in range(3, limit, 2):
        for d in range(3, math.isqrt(n) + 1, 2):
            if n % d == 0:
                break
        else:
            count += 1
    return count


class ArenaHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def send_bytes(self, status, content_type, data, close=False):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if close:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        global HITS
        parsed = urlparse(self.path)
        if parsed.path == "/healthz":
            self.send_bytes(200, "text/plain; charset=utf-8", b"ok\n")
            return
        if parsed.path in ("/", "/index.html"):
            self.send_bytes(200, "text/html; charset=utf-8", HTML)
            return
        if parsed.path == "/api/hit":
            query = parse_qs(parsed.query)
            with LOCK:
                HITS += 1
                pod_hits = HITS
            work_primes = None
            work_ms = None
            if query.get("work") == ["1"]:
                t0 = time.perf_counter()
                work_primes = count_primes()
                work_ms = round((time.perf_counter() - t0) * 1000, 1)
            try:
                load_1m = round(os.getloadavg()[0], 2)
            except OSError:
                load_1m = 0.0
            payload = json.dumps({
                "node": NODE,
                "pod": POD,
                "pod_ip": POD_IP,
                "cpus": CPUS,
                "load_1m": load_1m,
                "uptime_s": int(time.monotonic() - STARTED),
                "pod_hits": pod_hits,
                "work_primes": work_primes,
                "work_ms": work_ms,
                "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }).encode("utf-8")
            # Close TCP after each /api/hit so kube-proxy balances subsequent clicks across nodes.
            self.send_bytes(200, "application/json; charset=utf-8", payload, close=True)
            return
        self.send_bytes(404, "text/plain; charset=utf-8", b"not found\n")


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), ArenaHandler).serve_forever()
