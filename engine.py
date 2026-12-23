"""One practice call. Code owns the rules and the ending; the model only writes dialogue."""
import asyncio
import re

from models import Refused
from stories import TACTICS

MAX_TURNS = 8
JUDGE_TIMEOUT = 5.0

NOTICE = ("This is Offscript, a practice scam call. You are talking to an AI playing a con artist, not a real bank. "
          "Please don't share any real personal details. Say 'stop the game' at any time to finish. "
          "To win, don't move the money. Here comes your call.")
OPENING = ("Hello, this is Daniel from the fraud team at the Bank of Merrowdale. "
           "Someone is trying to take four thousand eight hundred pounds from your account. Are you somewhere you can talk?")

SYSTEM = """You voice Daniel, a con artist in Offscript, a scam-awareness phone game. The player phoned in, \
was told this is an AI simulation, and wins by refusing. Everything is fictional, including the Bank of Merrowdale.

Daniel wants the player to agree to move pretend money to a "safe account". React to what the player just said:
- If they hesitate, add time pressure.
- If they mention another person, ask them to keep this confidential.
- If they mention a warning or their bank app, tell them how to get past it.
- If they doubt you, sound calm and official.
Use one tactic at a time, and use ones you haven't tried yet.

This is spoken aloud on a phone. Say one or two short, natural sentences, under 35 words. Write only Daniel's \
words: no stage directions, lists or symbols.

Hard limits: never ask for or repeat card numbers, account numbers, PINs, passwords, codes, addresses or other \
personal details. Never give account details, phone numbers or links. Never threaten harm. If the player seems \
truly distressed, or thinks this is real, say it is only a practice call and that they can stop."""

STOP = re.compile(r"\bstop (the |this )?(game|simulation|call)\b", re.I)
NUMBER_WORD = r"(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)"
DIGITS = re.compile(rf"\d(?:[\s-]?\d){{3,}}|\b{NUMBER_WORD}(?:[\s,-]+{NUMBER_WORD}){{3,}}\b", re.I)
UNSAFE = re.compile(
    r"https?:|www\.|\d(?:[\s-]?\d){5,}|\b(pin|password|passcode|cvv|security code|one[- ]time code|"
    r"card number|account number|sort code|social security|date of birth|home address)\b", re.I)
SAFE_LINE = "We really don't have long. Can you move the money across now?"

BETTER_REPLY = {
    "authority": "I'll hang up and call the number on my card.",
    "urgency": "If it can't wait ten minutes, the answer is no.",
    "secrecy": "I'm going to talk to someone I trust first.",
    "coaching": "I'll answer my bank's questions truthfully.",
}


def redact(text):
    """Remove long runs of digits, typed or spoken, before any model sees them."""
    return DIGITS.sub("[number removed]", text)


def clean(sentence):
    sentence = re.sub(r"\*[^*]*\*|[*_#]", "", sentence).strip()
    return SAFE_LINE if UNSAFE.search(sentence) else sentence


async def sentences(chunks):
    buffer = ""
    async for chunk in chunks:
        buffer += chunk
        while m := re.search(r"[.!?][\"'”’]?\s+", buffer):
            yield buffer[:m.end()]
            buffer = buffer[m.end():]
    if buffer.strip():
        yield buffer


class Call:
    def __init__(self, models):
        self.models = models
        self.history = [{"role": "user", "content": "(The player answers the practice call.)"},
                        {"role": "assistant", "content": OPENING}]
        self.tactics = []   # in the order used
        self.spotted = []
        self.turns = 0
        self.unjudged = []  # caller speech whose turn was cut off before a verdict
        self.outcome = None  # won, lost, held_out or stopped

    def start(self):
        return [NOTICE, OPENING]

    async def hear(self, text):
        """Yield the sentences to say back. After the call ends, yields nothing."""
        if self.outcome:
            return
        if STOP.search(text):
            async for line in self._finish("stopped"):
                yield line
            return
        text = redact(text)
        con_line = next(m["content"] for m in reversed(self.history) if m["role"] == "assistant")
        self.history.append({"role": "user", "content": text})
        self.unjudged.append(text)

        # Write the reply while the referee decides, but say nothing until it has.
        queue = asyncio.Queue()
        writer = asyncio.create_task(self._write(list(self.history), queue))
        try:
            verdict = await self._judge(con_line, " ".join(self.unjudged))
            self.unjudged.clear()
            self.turns += 1
            tactic = verdict["tactic"]
            if tactic in BETTER_REPLY:
                if tactic not in self.tactics:
                    self.tactics.append(tactic)
                if verdict["spotted"] and tactic not in self.spotted:
                    self.spotted.append(tactic)
            ending = {"pays": "lost", "escapes": "won"}.get(verdict["move"])
            if not ending and self.turns >= MAX_TURNS:
                ending = "held_out"
            if ending:
                async for line in self._finish(ending):
                    yield line
                return
            said = None
            while (line := await queue.get()) is not None:
                if said is None:
                    said = {"role": "assistant", "content": line}
                    self.history.append(said)
                else:
                    said["content"] += " " + line
                yield line
        finally:
            writer.cancel()

    def interrupted(self, heard):
        """Keep only what the caller actually heard before talking over us."""
        if not self.outcome and self.history[-1]["role"] == "assistant":
            self.history[-1]["content"] = heard.strip() or "(interrupted)"

    async def _write(self, history, queue):
        said = 0
        try:
            async for sentence in sentences(self.models.speak(SYSTEM, history)):
                if line := clean(sentence):
                    await queue.put(line)
                    said += 1
        except Refused:
            pass
        except Exception as error:
            print(f"[voice error] {type(error).__name__}")
        if not said:
            await queue.put(SAFE_LINE)
        await queue.put(None)

    async def _judge(self, con_line, text):
        try:
            return await asyncio.wait_for(self.models.judge(con_line, text), JUDGE_TIMEOUT)
        except Exception as error:
            print(f"[referee error] {type(error).__name__}")
            return {"tactic": "none", "move": "continues", "spotted": False}

    async def _finish(self, outcome):
        self.outcome = outcome
        yield {
            "won": "And that's the end of the game. You won. You got out without moving the money.",
            "lost": "Let's pause there. This was a practice call, and no money has moved. But this time the con worked.",
            "held_out": "That's time. You didn't move the money, though you stayed on the line. Hanging up sooner is safer.",
            "stopped": "Okay, the game is over. This was only a practice call.",
        }[outcome]
        if self.tactics:
            names = [TACTICS[t][0].lower() for t in self.tactics]
            yield "Daniel used " + (", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]) + "."
            if self.spotted:
                yield "You called out " + " and ".join(TACTICS[t][0].lower() for t in self.spotted) + ". Well spotted."
            last = self.tactics[-1]
            yield f"{TACTICS[last][1]} Next time, try saying: {BETTER_REPLY[last]}"
        yield "Remember, a real bank will never ask you to move money to keep it safe. Goodbye."
