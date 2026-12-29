# Copyright (C) 2026 chatvault-mcp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Synthetic manual-takeover tests for the live call view and audio route."""
from http.client import HTTPConnection
import json
import threading
import time
from urllib.parse import urlsplit

import pytest

from chatvault_mcp.voice import live, macos_audio, transcripts
from chatvault_mcp.voice.agent import AgentOptions, Takeover
from tests.test_voice_call_audio import (
    _assert_restored,
    isolate_audio as isolate_audio,
    live_call as live_call,
    route as route,
)


def _request(url, method="GET", *, body=None, lang="en-US"):
    parts = urlsplit(url)
    conn = HTTPConnection(parts.hostname, parts.port, timeout=4)
    try:
        headers = {"Host": parts.netloc, "Accept-Language": lang}
        if method == "POST":
            raw = json.dumps(body).encode()
            headers.update({
                "Origin": "http://" + parts.netloc,
                "Content-Type": "application/json",
                "Content-Length": str(len(raw)),
            })
        else:
            raw = None
        conn.request(method, parts.path, raw, headers)
        response = conn.getresponse()
        return response.status, response.getheader("X-Call-Ended"), response.read().decode()
    finally:
        conn.close()


def test_takeover_control_is_idempotent_and_safe_without_live_call():
    control = Takeover()
    seen = []
    control.listen(lambda: seen.append("takeover"))
    assert control.status() == "inactive" and not control.requested
    assert control.request() is True and control.request() is False
    assert seen == ["takeover"] and control.requested_at is not None
    assert control.status() == "taken_over"
    control.end()
    assert control.status() == "taken_over" and control.request() is False

    pending = Takeover()
    assert pending.request() is True
    called = []
    pending.listen(lambda: called.append("late"))
    assert called == ["late"]

    ended = Takeover()
    ended.end()
    assert ended.status() == "ended"
    ended.listen(lambda: called.append("ignored"))
    assert ended.request() is True and ended.status() == "taken_over"
    assert called == ["late"]


def test_session_restore_now_restores_silent_route_during_active_call_and_repeats(route):
    route.process = macos_audio.WeChatAudio(12, (78,), (42,))
    session = route.session(route="silent")
    session.start()
    assert route.defaults == {"input": 42, "output": 78}
    route.events.clear()

    assert session.restore_now() is True
    _assert_restored(route)
    assert ("input", 139) in route.events and ("output", 117) in route.events
    assert route.process.mic_pid == 12
    restored_events = list(route.events)

    assert session.restore_now() is True
    assert route.events == restored_events
    session.close()
    assert route.events == restored_events

    unused = route.session()
    assert unused.restore_now() is True and unused.restore_now() is True
    assert route.events == restored_events


def test_view_takeover_records_one_local_event_and_safe_repeat(tmp_path):
    control = Takeover()
    call = transcripts.Conversation("openai-live", tmp_path / "calls", takeover=control)
    call.status("connecting")
    view = transcripts.CallView(call)
    try:
        status, _, page = _request(view.url)
        assert status == 200 and 'id="takeover-button"' in page
        assert "Take over call" in page and 'data-status="inactive"' in page
        assert "steering-" not in page
        assert _request(view.url, "POST", body={"text": "hello"})[0] == 403
        assert _request(view.url, "POST", body={"action": "other"})[0] == 400
        assert _request(view.url, "POST", body={"action": "takeover"})[:2] == (202, None)
        assert control.requested and call.taken_over and call.state == "taken_over"
        assert _request(view.url, "POST", body={"action": "takeover"})[0] == 202
        status, _, page = _request(view.url, lang="zh-CN")
        assert status == 200 and "接管通话" in page
        assert 'id="takeover-status" data-status="taken_over"' in page
        assert "已接管" in page
        button = page.split('id="takeover-button"', 1)[1].split(">", 1)[0]
        assert " disabled" in button
        records = [json.loads(line) for line in
                   (tmp_path / "calls" / (call.id + ".jsonl")).read_text(encoding="utf-8").splitlines()]
        assert [item.get("event") for item in records].count("takeover") == 1
        assert _request(view.url, "POST", body={"action": "takeover"})[0] == 202
    finally:
        call.close()
        view.delivered.set()
        view.close()

    saved = transcripts.load_saved(tmp_path / "calls", call.id)
    assert saved.taken_over and saved.state == "ended"
    assert "Manually taken over" in transcripts.render_call(saved, False, saved.state)
    assert "已手动接管" in transcripts.render_call(saved, True, saved.state)


def test_inactive_view_takeover_is_safe_before_call(tmp_path):
    call = transcripts.Conversation("openai-live", tmp_path / "calls")
    view = transcripts.CallView(call)
    try:
        status, _, body = _request(view.url, "POST", body={"action": "takeover"})
        assert status == 202 and json.loads(body) == {"status": "taken_over"}
        assert call.state == "taken_over" and call.taken_over
        assert _request(view.url, "POST", body={"action": "takeover"})[0] == 202
    finally:
        call.close()
        view.delivered.set()
        view.close()


def test_live_backend_takeover_cancels_steering_without_active_call():
    backend = live.LiveBackend(None, "voice", lambda _: None, False,
                               agent=AgentOptions(steering=True))
    steering = backend.steering
    steering.take(True)
    steering.submit("synthetic direction")
    assert steering.status() == "queued"
    assert backend.takeover.request() is True
    assert steering.status() == "ended"
    with pytest.raises(RuntimeError):
        steering.submit("after takeover")
    assert backend.takeover.request() is False
    assert backend.result()["taken_over"] is True


@pytest.mark.parametrize("route_name", ["speaker", "silent"])
def test_live_view_takeover_stops_media_and_restores_route(live_call, route, monkeypatch, route_name):
    live_call.scenario = "takeover"
    if route_name == "silent":
        route.process = macos_audio.WeChatAudio(12, (78,), (42,))
    outcomes = []
    errors = []
    workers = []

    def drive(url):
        parts = urlsplit(url)
        conn = HTTPConnection(parts.hostname, parts.port, timeout=4)
        posted = False
        try:
            for _ in range(250):
                conn.request("GET", parts.path, headers={"Accept-Language": "en"})
                response = conn.getresponse()
                page = response.read().decode()
                if (not posted and 'data-status="active"' in page
                        and live_call.played
                        and any(item["type"] == "session.input_audio.append"
                                for item in live_call.messages)):
                    conn.request(
                        "POST", parts.path, json.dumps({"action": "takeover"}),
                        {"Origin": "http://" + parts.netloc, "Content-Type": "application/json"},
                    )
                    post = conn.getresponse()
                    outcomes.append((post.status, json.loads(post.read())))
                    posted = True
                if posted and response.getheader("X-Call-Ended") == "1":
                    return
                time.sleep(0.02)
        except Exception as exc:  # pragma: no cover - surface worker failure
            errors.append(exc)
        finally:
            conn.close()

    def open_view(view):
        worker = threading.Thread(target=drive, args=(view.url,))
        workers.append(worker)
        worker.start()

    monkeypatch.setattr(transcripts.CallView, "open", open_view)
    result, payload = live_call.invoke("--route", route_name, "--view", max_seconds=3)
    for worker in workers:
        worker.join(timeout=4)
    assert not errors, errors
    assert outcomes == [(202, {"status": "taken_over"})], result.stderr
    assert result.exit_code == 0, result.output
    assert payload["outcome"]["reason"] == "manual_takeover"
    assert payload["taken_over"] is True and payload["outcome"]["taken_over"] is True
    assert any(item.get("event") == "takeover" for item in payload["outcome"]["events"])
    assert live_call.closed and live_call.killed and live_call.players == 1
    closed_at = next(i for i, item in enumerate(live_call.messages) if item["type"] == "session.close")
    assert not any(item["type"] == "session.input_audio.append"
                   for item in live_call.messages[closed_at + 1:])
    assert route.process.mic_pid == 12
    _assert_restored(route)
