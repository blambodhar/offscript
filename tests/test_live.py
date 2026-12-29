import asyncio

from fastapi.testclient import TestClient

from src import server
from tests.fakes import Fake
from tools import live


def test_hosted_server_has_no_screen_and_no_watchers():
    assert server.watchers == []
    client = TestClient(server.app)
    assert "/events" not in client.get("/").text and client.get("/events").status_code == 404


def test_screen_only_answers_to_this_computer():
    client = TestClient(live.screen)
    assert client.get("/", headers={"host": "localhost:8001"}).status_code == 200
    assert client.get("/", headers={"host": "game.trycloudflare.com"}).status_code == 400


def test_demo_call_reaches_the_screen(monkeypatch):
    monkeypatch.setattr(server, "watchers", [live.watch])
    monkeypatch.setattr(live, "DEMO", ["My number is 4111 1111 1111 1111", "You're rushing me"])
    monkeypatch.setattr(live, "Models", lambda: Fake(named="urgency"))
    asyncio.run(live.demo(speed=1000))
    kinds = [e["kind"] for e in live.events]
    assert kinds[0] == "start" and kinds[-1] == "closed"
    assert "4111" not in str(live.events)
    assert [e for e in live.events if e["kind"] == "score"][-1]["spotted"] == ["urgency"]


def test_an_older_call_cannot_write_over_a_newer_one():
    live.watch({"call": 1, "kind": "start"})
    live.watch({"call": 2, "kind": "start"})
    live.watch({"call": 1, "kind": "line", "text": "old"})
    assert live.events == [{"call": 2, "kind": "start"}]
