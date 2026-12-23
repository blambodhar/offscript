import asyncio


class Fake:
    def __init__(self, move="continues", tactic="urgency", named="none", reply="Please hurry. We have ten minutes.", error=None):
        self.verdict = {"move": move, "tactic": tactic, "named": named}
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
