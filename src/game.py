"""One practice call. Code owns the rules and the ending; the model only writes dialogue."""
import asyncio
import re

from src.models import Refused
from src.safety import clean, redact
from src.script import BETTER_REPLY, CLOSING, ENDINGS, NOTICE, OPENING, SAFE_LINE, SYSTEM, TACTICS

MAX_TURNS = 10
JUDGE_TIMEOUT = 5.0
STOP = re.compile(r"\bstop (the |this )?(game|simulation|call)\b", re.I)


async def sentences(chunks):
    buffer = ""
    async for chunk in chunks:
        buffer += chunk
        while m := re.search(r"[.!?][\"'”’]?\s+", buffer):
            yield buffer[:m.end()]
            buffer = buffer[m.end():]
    if buffer.strip():
        yield buffer


def spoken_list(tactics):
    names = [TACTICS[t][0].lower() for t in tactics]
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))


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
            tactic = verdict["tactic"]
            if tactic in BETTER_REPLY and tactic not in self.tactics:
                self.tactics.append(tactic)
            named = verdict["named"]
            if named in self.tactics and named not in self.spotted:  # credit only what Daniel really did
                self.spotted.append(named)
            ending = {"pays": "lost", "escapes": "won"}.get(verdict["move"])
            if not ending and self.turns + 1 >= MAX_TURNS:
                ending = "held_out"
            if ending:
                self.turns += 1
                async for line in self._finish(ending):
                    yield line
                return
            said = None
            while (line := await queue.get()) is not None:
                if said is None:
                    self.turns += 1
                    said = {"role": "assistant", "content": line}
                    self.history.append(said)
                else:
                    said["content"] += " " + line
                yield line
        finally:
            writer.cancel()

    def unheard(self):
        """The caller kept talking before our reply played, so forget it: this is still the same turn."""
        if not self.outcome and self.turns and self.history[-1]["role"] == "assistant":
            self.history.pop()
            self.turns -= 1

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
            return {"tactic": "none", "move": "continues", "named": "none"}

    def _score(self):
        total = f"Your score is {len(self.spotted)} out of {len(self.tactics)}."
        if self.spotted:
            return f"{total} You called out {spoken_list(self.spotted)}. Well spotted."
        return f"{total} You can score by saying out loud what he's doing."

    async def _finish(self, outcome):
        self.outcome = outcome
        yield ENDINGS[outcome]
        if self.tactics:
            yield f"Daniel used {spoken_list(self.tactics)}."
            if outcome != "stopped":
                yield self._score()
            last = self.tactics[-1]
            yield f"{TACTICS[last][1]} Next time, try saying: {BETTER_REPLY[last]}"
        yield CLOSING
