"""Run the request expression against a local module, never the real app."""
import json
import os
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ask
import cdp


class RequestPage:
    def __init__(self, tmp_path, header, status_key="responseStatus", status=429):
        (tmp_path / "package.json").write_text('{"type":"module"}')
        assets = tmp_path / "assets"
        assets.mkdir()
        module = assets / "chatgpt-request-standin.js"
        module.write_text("""
            export const Request = {async safeGet(route, options) {
                options.onResponseHeadersReceived(new Headers({
                    'Retry-After': %s, 'X-Private': 'private-header-sentinel'
                }));
                throw Object.assign(new Error('private-body-sentinel'), {
                    [%s]: %s
                });
            }};
        """ % (json.dumps(header), json.dumps(status_key), json.dumps(status)))
        self.url = module.as_uri()

    def evaluate(self, expression):
        # The exact ask.py expression imports and calls the stand-in Request.
        script = """
            globalThis.performance = {getEntriesByType: () => [{name: %s}]};
            globalThis.document = {querySelectorAll: () => []};
            Date.now = () => Date.parse('Tue, 13 Oct 2026 15:00:00 GMT');
            process.stdout.write(String(await (%s)));
        """ % (json.dumps(self.url), expression)
        done = subprocess.run([shutil.which("node"), "--input-type=module",
                               "-e", script], capture_output=True, text=True,
                              check=True, timeout=5)
        return done.stdout


@pytest.mark.parametrize("header,expected", [
    ("17", 17), (" 17 ", 17),
    ("Tue, 13 Oct 2026 15:00:30 GMT", 30),
    ("Tue, 13 Oct 2026 14:59:00 GMT", 0),
    ("not-a-date", 0), ("", 0),
])
@pytest.mark.parametrize("status_key", ["responseStatus", "status"])
def test_request_returns_only_status_and_parsed_retry_delay(
        tmp_path, header, expected, status_key):
    got = ask._app_get_once(RequestPage(tmp_path, header, status_key),
                            ask.GRAPH_ROUTE, "issued-id")
    assert got == (None, "the app request failed: Error (HTTP 429) for "
                   + ask.GRAPH_ROUTE, 429, expected)
    assert "sentinel" not in repr(got)


class Replies:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.calls = 0

    def evaluate(self, expression):
        self.calls += 1
        return json.dumps(next(self.replies))


def _failure(status=429, retry_after=0):
    return {"error": f"the app request failed: Error (HTTP {status})",
            "status": status, "retry_after": retry_after}


def test_backoff_grows_and_caps_and_honours_retry_after(monkeypatch, capsys):
    pauses = []
    monkeypatch.setattr(ask, "pause", pauses.append)
    page = Replies([_failure()] * 7 + [_failure(retry_after=120), {"body": "ok"}])
    assert ask.app_get(page, ask.GRAPH_ROUTE, "issued-id") == ("ok", None)
    assert pauses == [2, 4, 8, 16, 32, 60, 60, 120]
    assert page.calls == 9
    assert "read retry 8" in capsys.readouterr().err


@pytest.mark.parametrize("status", [408, 425, 429, 500, 502, 503, 504, 599])
def test_app_retryable_http_statuses_recover(monkeypatch, status):
    monkeypatch.setattr(ask, "pause", lambda seconds: None)
    page = Replies([_failure(status), {"body": "ok"}])
    assert ask.app_get(page, ask.STREAM_ROUTE, "issued-id") == ("ok", None)
    assert page.calls == 2


@pytest.mark.parametrize("status", [400, 401, 403, 404, 409])
def test_permanent_http_errors_are_not_retried(status):
    page = Replies([_failure(status)])
    _, err = ask.app_get(page, ask.GRAPH_ROUTE, "issued-id")
    assert f"HTTP {status}" in err and page.calls == 1


def test_only_an_explicit_native_network_failure_is_retried(monkeypatch):
    pauses = []
    monkeypatch.setattr(ask, "pause", pauses.append)
    failure = {"error": "the app request failed: Error", "status": None,
               "network": True}
    page = Replies([failure, {"body": "ok"}])
    assert ask.app_get(page, ask.GRAPH_ROUTE, "issued-id") == ("ok", None)
    assert pauses == [2] and page.calls == 2
    page = Replies([dict(failure, network=False)])
    assert ask.app_get(page, ask.GRAPH_ROUTE, "issued-id")[1]
    assert page.calls == 1


def test_backoff_cannot_start_another_read_after_the_deadline(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(ask.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(ask.time, "sleep", lambda seconds: now.__setitem__(
        0, now[0] + seconds))
    page = Replies([_failure(retry_after=300), {"body": "must not read"}])
    with cdp.bounded(5), pytest.raises(TimeoutError):
        ask.app_get(page, ask.GRAPH_ROUTE, "issued-id")
    assert now[0] == 5 and page.calls == 1


def test_expired_deadline_does_not_read(monkeypatch):
    monkeypatch.setattr(ask.time, "monotonic", lambda: 10)
    page = Replies([])
    with cdp.bounded(5), pytest.raises(TimeoutError):
        ask.app_get(page, ask.GRAPH_ROUTE, "issued-id")
    assert page.calls == 0
