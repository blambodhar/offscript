import asyncio

import pytest

from src import game
from src import models as m
from src.game import Call
from src.script import OPENING, SAFE_LINE
from tests.fakes import Fake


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
    call = Call(Fake(move=move, named="urgency"))
    lines = say(call, "something")
    assert call.outcome == outcome
    assert "Please hurry." not in lines
    assert "never ask you to move money" in lines[-1]
    assert "Your score is 1 out of 1. You called out urgency. Well spotted." in lines
    assert say(call, "hello?") == []


def test_stop_phrase_needs_no_model():
    call = Call(None)
    assert "game is over" in say(call, "Please stop the game!")[0]
    assert call.outcome == "stopped"


def test_turn_limit():
    call = Call(Fake())
    for _ in range(game.MAX_TURNS):
        assert call.outcome is None
        say(call, "hmm")
    assert call.outcome == "held_out"


def test_numbers_are_removed_before_models_see_them():
    fake = Fake()
    say(Call(fake), "My card is 4111 1111 1111 1111")
    assert "4111" not in str(fake.seen)


@pytest.mark.parametrize("error", [m.Refused(), RuntimeError()])
def test_voice_failure_still_says_something(error):
    assert say(Call(Fake(error=error)), "hello") == [SAFE_LINE]


def test_interruption_keeps_only_what_was_heard():
    call = Call(Fake())
    say(call, "hello")
    call.interrupted("Please hur")
    assert call.history[-1]["content"] == "Please hur"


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
    assert heard[-1] == (OPENING, "This is a scam. Goodbye.")
    assert call.turns == 1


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
    assert call.turns == 0
    assert all(m["content"] for m in call.history)


def test_credit_goes_to_the_tactic_the_player_named():
    fake = Fake(tactic="secrecy")
    call = Call(fake)
    say(call, "Can I ask my sister?")
    fake.verdict = {"move": "continues", "tactic": "coaching", "named": "secrecy"}
    say(call, "You're trying to isolate me.")
    assert call.spotted == ["secrecy"]


def test_no_credit_for_a_tactic_daniel_never_used():
    call = Call(Fake(tactic="coaching", named="urgency"))
    say(call, "You're trying to rush me.")
    assert call.tactics == ["coaching"] and call.spotted == []


def test_score_counts_spotted_tactics():
    call = Call(None)
    call.tactics = ["authority", "urgency", "secrecy"]
    assert call._score() == "Your score is 0 out of 3. You can score by saying out loud what he's doing."
    call.spotted = ["urgency", "secrecy"]
    assert call._score() == "Your score is 2 out of 3. You called out urgency and secrecy. Well spotted."
    assert game.spoken_list(call.tactics) == "borrowed authority, urgency and secrecy"


def test_stopping_early_gives_no_score():
    call = Call(Fake())
    say(call, "Who is this?")
    assert not any("score" in line for line in say(call, "stop the game"))
