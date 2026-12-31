"""A2: a small local relay between the pipeline and Gemini, so that the pipeline itself stays unchanged (docs/DESIGN.md, A2).

- Holds the API key. The pipeline gets a dummy key, and nothing here logs or returns the real one.
- Allows one model only and passes on only messages and the token limit, so no paid model, tool or search can be used.
- Keeps requests apart and waits out the limit per minute. Google's error texts name "billing" for this limit too, which the
  pipeline would take for a used-up day.
- Remembers when the quota of the day is used up. It resets at midnight Pacific time.
"""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

MODEL = "gemini-helium"
UPSTREAM = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
PACIFIC = ZoneInfo("America/Los_Angeles")
PASS_ON = ("model", "messages", "max_tokens")
PORT = 8091
MAX_WAIT_S = 600          # waiting for the limit per minute; the pipeline's own timeout is 900 s
UPSTREAM_TIMEOUT_S = 840


def next_reset(now: float) -> float:
    """The next midnight Pacific time, plus two minutes."""
    day = datetime.fromtimestamp(now, PACIFIC).date() + timedelta(days=1)
    return datetime(day.year, day.month, day.day, 0, 2, tzinfo=PACIFIC).timestamp()


def kind_of_429(body: str) -> str:
    """none = no free quota for this model; day = used up until the reset; minute = wait a little."""
    if re.search(r"limit:\s*0\b|\"quotaValue\":\s*\"0\"", body):
        return "none"
    return "day" if re.search(r"PerDay|per day", body) else "minute"


def retry_delay(body: str) -> float:
    m = re.search(r"\"retryDelay\":\s*\"([\d.]+)s\"|retry in ([\d.]+)\s*s", body)
    return float(m.group(1) or m.group(2)) + 1 if m else 30.0


class Relay:
    def __init__(self, key: str, log: Path, interval_s: float = 13.0, upstream: str = UPSTREAM, sleep=time.sleep):
        self._key, self.log_path, self.interval_s, self.upstream, self.sleep = key, log, interval_s, upstream, sleep
        self.lock = threading.Lock()
        self.last_sent = 0.0
        self.quota_back_at = 0.0
        self.fatal = ""       # a problem that waiting does not solve

    def log(self, **kw) -> None:
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(self._hide(json.dumps({"t": datetime.now().isoformat(timespec="seconds"), **kw})) + "\n")

    def _hide(self, text: str) -> str:
        return text.replace(self._key, "<key>")

    def _fail(self, status: int, message: str) -> tuple[int, bytes]:
        self.log(answered=status, error=message[:500])
        return status, json.dumps({"error": {"code": status, "message": self._hide(message)}}).encode()

    def handle(self, request: dict) -> tuple[int, bytes]:
        if request.get("model") != MODEL or request.get("tools"):
            return self._fail(400, f"the relay allows only {MODEL} and no tools")
        with self.lock:       # one request at a time
            if self.fatal:
                return self._fail(403, self.fatal)
            if time.time() < self.quota_back_at:
                return self._fail(429, "PerDay quota used up")
            body = {k: request[k] for k in PASS_ON if k in request}
            waited = 0.0
            while True:
                self.sleep(max(0.0, self.last_sent + self.interval_s - time.time()))
                self.last_sent = t0 = time.time()
                try:
                    r = httpx.post(self.upstream, json=body, headers={"Authorization": f"Bearer {self._key}"},
                                   timeout=UPSTREAM_TIMEOUT_S - waited)
                except httpx.HTTPError as e:
                    return self._fail(503, f"{type(e).__name__} from the provider")
                if r.status_code == 200:
                    self.log(status=200, s=round(time.time() - t0, 1), usage=r.json().get("usage"))
                    return 200, r.content
                self.log(status=r.status_code, error=r.text[:1500])
                if r.status_code == 429:
                    kind = kind_of_429(r.text)
                    if kind == "none":
                        self.fatal = f"no free quota for {MODEL}"
                        return self._fail(403, self.fatal)
                    if kind == "day":
                        self.quota_back_at = next_reset(time.time())
                        return self._fail(429, "PerDay quota used up")
                    delay = retry_delay(r.text)
                    if waited + delay <= MAX_WAIT_S:
                        waited += delay
                        self.sleep(delay)
                        continue
                    return self._fail(503, "the limit per minute did not clear")
                if r.status_code in (400, 401, 403, 404):
                    self.fatal = self._hide(f"Google answers {r.status_code}: {r.text[:300]}")
                    return self._fail(r.status_code, self.fatal)
                return self._fail(r.status_code, r.text[:300])     # 5xx: the pipeline tries again by itself

    def serve(self, port: int = PORT) -> str:
        """Starts the relay in the background and returns its base URL. The port is fixed: the pipeline's cache keys hold the URL."""
        relay = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                try:
                    data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except ValueError:
                    data = {}
                if self.path == "/v1/chat/completions":
                    status, body = relay.handle(data)
                else:         # llama-server endpoints that the pipeline tries, such as /tokenize
                    status, body = 404, b"{}"
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{server.server_address[1]}/v1"
