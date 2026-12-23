import asyncio

import pytest

from src import models as m


@pytest.mark.parametrize("fault", ["slow", "error"])
def test_backup_takes_over(monkeypatch, fault):
    monkeypatch.setattr(m, "FIRST_TEXT_TIMEOUT", 0.05)
    models = m.Models.__new__(m.Models)
    models.openai = object()

    async def claude(system, history):
        if fault == "error":
            raise m.anthropic.APIConnectionError(request=None)
        await asyncio.sleep(5)
        yield "late"

    async def backup(system, history):
        yield "backup"
    models._claude, models._backup = claude, backup

    async def run():
        return [x async for x in models.speak("", [])]
    assert asyncio.run(run()) == ["backup"]


def test_backup_referee_takes_over():
    models = m.Models.__new__(m.Models)
    models.openai = object()

    async def broken(line):
        raise m.anthropic.APIConnectionError(request=None)

    async def backup(line):
        return {"move": "escapes", "tactic": "none", "named": "none"}
    models._claude_judge, models._backup_judge = broken, backup
    assert asyncio.run(models.judge("a", "b"))["move"] == "escapes"
