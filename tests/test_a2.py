"""A2: the relay between the pipeline and Gemini. No network: a fake provider on this machine."""
import json
import re
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from agent import llm
from agent.config import RoleConfig
from scripts.a2 import relay as R
from scripts.a2.run_a2 import SETTINGS, provider_error

KEY = "AQ.secret-test-key"
MINUTE = json.dumps([{"error": {"code": 429, "message": "You exceeded your current quota, please check your plan and billing details. "
                                "Please retry in 7.5s.", "details": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}]}}])
DAY = MINUTE.replace("PerMinute", "PerDay")
NONE = MINUTE.replace("Please retry", "limit: 0, Please retry")
OK = json.dumps({"id": "1", "object": "chat.completion", "created": 1, "model": R.MODEL, "choices": [
    {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "hi"}}],
    "usage": {"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4}})


@pytest.fixture
def setup(tmp_path):
    """A relay in front of a provider that gives the listed answers."""
    answers, seen, slept = [], [], []

    class Fake(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append((dict(self.headers), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            status, body = answers.pop(0)
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    relay = R.Relay(KEY, tmp_path / "relay.log", interval_s=0, upstream=f"http://127.0.0.1:{server.server_address[1]}/", sleep=slept.append)
    relay.url = relay.serve(port=0)
    yield relay, answers, seen, slept
    server.shutdown()


def ask(relay, model=R.MODEL):
    p = llm.OpenAICompatProvider(RoleConfig(base_url=relay.url, api_key="local", model=model, reasoning_effort=""))
    return llm.OpenAICompatProvider.complete.__wrapped__(p, [{"role": "user", "content": "x"}], 0.2, 100, sampling={"top_k": 5})


def test_only_messages_and_the_limit_are_passed_on_and_the_key_stays_out_of_the_log(setup):
    relay, answers, seen, _ = setup
    answers += [(200, OK), (400, f"bad key {KEY}")]
    assert ask(relay).text == "hi"
    headers, body = seen[0]
    assert set(body) == {"model", "messages", "max_tokens"} and headers["Authorization"] == f"Bearer {KEY}"
    with pytest.raises(Exception) as e:
        ask(relay)
    assert KEY not in str(e.value) and KEY not in relay.log_path.read_text() + relay.fatal


def test_other_models_never_reach_google(setup):
    relay, _, seen, _ = setup
    with pytest.raises(Exception, match="allows only"):
        ask(relay, "gemini-4-carbon")
    assert not seen


def test_limit_per_minute_is_waited_out(setup):
    relay, answers, _, slept = setup
    answers += [(429, MINUTE), (200, OK)]
    assert ask(relay).text == "hi" and 8.5 in slept and not relay.quota_back_at


def test_used_up_day_is_seen_as_quota_by_the_pipeline_and_sends_nothing_more(setup):
    relay, answers, seen, _ = setup
    answers += [(429, DAY)]
    for _ in range(2):
        with pytest.raises(Exception) as e:
            ask(relay)
        assert llm._is_hard_quota(e.value)
    assert len(seen) == 1 and relay.quota_back_at > 0


def test_no_free_quota_stops_everything(setup):
    relay, answers, _, _ = setup
    answers += [(429, NONE)]
    with pytest.raises(Exception, match="no free quota"):
        ask(relay)
    assert relay.fatal


def test_reset_is_midnight_pacific():
    now = datetime(2026, 12, 31, 12, 0, tzinfo=R.PACIFIC).timestamp()
    assert datetime.fromtimestamp(R.next_reset(now), R.PACIFIC).strftime("%F %H:%M") == "2027-01-01 00:02"


def test_provider_errors_are_told_from_the_models_own(tmp_path):
    f = tmp_path / "events.jsonl"
    f.write_text(json.dumps({"type": "llm_call", "error": "empty response (finish_reason=stop)"}) + "\n")
    assert provider_error(f) == ""
    f.write_text(json.dumps({"type": "llm_call", "error": "RateLimitError: x"}) + "\n")
    assert provider_error(f) == "RateLimitError: x"


def test_harness_settings_are_those_of_the_5_of_15_run():
    sh = Path("scripts/run_d4.sh").read_text()
    exported = dict(re.findall(r"\b((?:HARNESS_\w+|MAX_ATTEMPTS|RETRIEVAL_TOKENS))=(\w+)", "\n".join(
        ln for ln in sh.splitlines() if ln.startswith("export"))))
    exported |= dict(re.findall(r"(HARNESS_\w+)=(\w+)", re.search(r"A\) echo \"(.*?)\"", sh).group(1)))
    assert {k: v for k, v in SETTINGS.items() if k.startswith("HARNESS_") or k in ("MAX_ATTEMPTS", "RETRIEVAL_TOKENS")} == exported
