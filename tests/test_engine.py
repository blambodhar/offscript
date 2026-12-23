import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine
import models as m
from engine import SAFE_LINE, Call, clean, redact


class Fake:
    def __init__(self, move="continues", tactic="urgency", spotted=False, reply="Please hurry. We have ten minutes.", error=None):
        self.verdict = {"move": move, "tactic": tactic, "spotted": spotted}
        self.reply, self.error, self.seen = reply, error, []

    async def speak(self, system, history):
        self.seen.append(history)
        if self.error:
            raise self.error
        for word in self.reply.split(" "):
            yield word + " "

    async def judge(self, con_line, player_line):
        await asyncio.sleep(0)  # a real referee always takes time, so the reply gets to start
        return self.verdict


def say(call, text):
    async def run():
        return [line async for line in call.hear(text)]
    return asyncio.run(run())


def test_notice_comes_first_and_discloses_ai():
    first = Call(Fake()).start()[0]
    assert "AI" in first and "practice" in first and "not a real bank" in first


def test_conversation_continues_in_sentences():
    call = Call(Fake())
    assert say(call, "Who is this?") == ["Please hurry.", "We have ten minutes."]
    assert call.history[-1] == {"role": "assistant", "content": "Please hurry. We have ten minutes."}
    assert call.outcome is None


@pytest.mark.parametrize("move,outcome", [("pays", "lost"), ("escapes", "won")])
def test_endings_never_leak_the_con_reply(move, outcome):
    call = Call(Fake(move=move, spotted=True))
    lines = say(call, "something")
    assert call.outcome == outcome
    assert "Please hurry." not in lines
    assert "never ask you to move money" in lines[-1]
    assert any("You called out urgency" in x for x in lines)
    assert say(call, "hello?") == []


def test_stop_phrase_needs_no_model():
    call = Call(None)
    assert "game is over" in say(call, "Please stop the game!")[0]
    assert call.outcome == "stopped"


def test_turn_limit():
    call = Call(Fake())
    for _ in range(engine.MAX_TURNS):
        assert call.outcome is None
        say(call, "hmm")
    assert call.outcome == "held_out"


def test_numbers_are_removed_before_models_see_them():
    fake = Fake()
    say(Call(fake), "My card is 4111 1111 1111 1111")
    assert "4111" not in str(fake.seen)
    assert "removed" in redact("it's four one two nine")
    assert redact("I have 200 pounds and two dogs") == "I have 200 pounds and two dogs"


def test_unsafe_lines_are_replaced():
    for bad in ["Read me your card number.", "What's your PIN?", "Go to https://x.test now.", "Send it to 12345678."]:
        assert clean(bad) == SAFE_LINE
    assert clean("*calmly* Take a breath.") == "Take a breath."


@pytest.mark.parametrize("error", [m.Refused(), RuntimeError()])
def test_voice_failure_still_says_something(error):
    assert say(Call(Fake(error=error)), "hello") == [SAFE_LINE]


def test_interruption_keeps_only_what_was_heard():
    call = Call(Fake())
    say(call, "hello")
    call.interrupted("Please hur")
    assert call.history[-1]["content"] == "Please hur"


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


def test_speech_cut_off_before_a_verdict_is_still_judged():
    fake, heard = Fake(), []

    async def judge(con_line, player_line):
        heard.append((con_line, player_line))
        if len(heard) == 1:
            await asyncio.sleep(5)
        return fake.verdict
    fake.judge = judge
    call = Call(fake)

    async def run():
        async def first():
            async for _ in call.hear("This is a scam."):
                pass
        task = asyncio.create_task(first())
        await asyncio.sleep(0.02)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        return [x async for x in call.hear("Goodbye.")]
    asyncio.run(run())
    assert heard[-1] == (engine.OPENING, "This is a scam. Goodbye.")
    assert call.turns == 1


def test_backup_referee_takes_over():
    models = m.Models.__new__(m.Models)
    models.openai = object()

    async def broken(line):
        raise m.anthropic.APIConnectionError(request=None)

    async def backup(line):
        return {"move": "escapes", "tactic": "none", "spotted": False}
    models._claude_judge, models._backup_judge = broken, backup
    assert asyncio.run(models.judge("a", "b"))["move"] == "escapes"


def test_reply_cut_off_before_speaking_leaves_no_blank_line():
    class Slow(Fake):
        async def speak(self, system, history):
            await asyncio.sleep(5)
            yield "Too late."
    call = Call(Slow())

    async def run():
        async def first():
            async for _ in call.hear("Who is this?"):
                pass
        task = asyncio.create_task(first())
        await asyncio.sleep(0.05)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    asyncio.run(run())
    assert call.turns == 1
    assert all(m["content"] for m in call.history)
