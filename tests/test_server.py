import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from twilio.request_validator import RequestValidator

from src import server
from tests.fakes import Fake


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PUBLIC_HOST", "game.test")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "secret")
    monkeypatch.setattr(server, "WORDS_PER_SECOND", 100000)
    monkeypatch.setattr(server.Session, "hang_up", lambda self: self.socket.send_json({"type": "end"}))
    return TestClient(server.app)


def sign(url, params=None):
    return {"X-Twilio-Signature": RequestValidator("secret").compute_signature(url, params or {})}


def relay(client):
    return client.websocket_connect("/relay", headers=sign("wss://game.test/relay"))


def turn(ws):
    out = []
    while True:
        m = ws.receive_json()
        out.append(m)
        if m["type"] == "end" or m.get("last"):
            return out


def test_voice_returns_relay_twiml(client):
    r = client.post("/voice", data={"CallSid": "CA1"}, headers=sign("https://game.test/voice", {"CallSid": "CA1"}))
    assert r.status_code == 200
    assert "<ConversationRelay" in r.text and 'url="wss://game.test/relay"' in r.text
    assert 'ignoreBackchannel="true"' in r.text and 'interruptSensitivity="medium"' in r.text


def test_unsigned_requests_are_rejected(client):
    assert client.post("/voice", data={"CallSid": "CA1"}).status_code == 403
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/relay"):
            pass


def test_call_from_notice_to_win(client, monkeypatch):
    fake = Fake()
    monkeypatch.setattr(server, "Models", lambda: fake)
    with relay(client) as ws:
        ws.send_json({"type": "setup"})
        notice, opening = turn(ws)[0], turn(ws)[0]
        assert "AI" in notice["token"] and notice["interruptible"] is False
        assert opening["interruptible"] is True
        ws.send_json({"type": "prompt", "voicePrompt": "Who is", "last": False})
        ws.send_json({"type": "prompt", "voicePrompt": "Who is this?", "last": True})
        assert [m["token"] for m in turn(ws)] == ["Please hurry. ", "We have ten minutes. ", ""]
        ws.send_json({"type": "info", "name": "tokensPlayed", "value": "Please hurry."})
        ws.send_json({"type": "interrupt", "utteranceUntilInterrupt": "Please hurry."})
        fake.verdict["move"] = "escapes"
        ws.send_json({"type": "prompt", "voicePrompt": "No. Goodbye.", "last": True})
        debrief = turn(ws)
        assert "You won" in debrief[0]["token"]
        assert len(debrief) == 1 and debrief[0]["last"] and debrief[0]["interruptible"] is False
        assert debrief[0]["token"].strip().endswith("Goodbye.")
        assert ws.receive_json() == {"type": "end"}
    assert fake.seen[-1][-2]["content"] == "Please hurry."


def test_silence_gets_a_nudge_then_ends(client, monkeypatch):
    monkeypatch.setattr(server, "Models", Fake)
    monkeypatch.setattr(server, "SILENCE_SECONDS", 0.05)
    monkeypatch.setattr(server, "HANG_UP_SECONDS", 0.05)
    with relay(client) as ws:
        ws.send_json({"type": "setup"})
        turn(ws), turn(ws)
        assert ws.receive_json()["token"].strip() == server.NUDGE
        assert "game is over" in turn(ws)[0]["token"]
        assert ws.receive_json() == {"type": "end"}


def test_render_hostname_is_used_without_public_host(monkeypatch):
    monkeypatch.delenv("PUBLIC_HOST", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "offscript.onrender.com")
    assert server.host() == "offscript.onrender.com"
