"""Show a call on screen as it happens. For testing and recording the demo video.

.venv/bin/python -m tools.live          take real calls, with the screen beside them
.venv/bin/python -m tools.live --demo   preview with a scripted caller and no phone

The phone app runs on port 8000, which the tunnel makes public. The screen runs on port 8001, which only
this computer can open. The current call is kept in memory and nothing is saved.
"""
import asyncio
import contextlib
import json
import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from src import server
from src.models import Models

PAGE = Path(__file__).with_name("live.html")
DEMO = [
    "Who is this?",
    "Hold on. Can I think about it first?",
    "You're trying to rush me.",
    "My sister's here. Can I ask her?",
    "You're trying to keep me from talking to my family.",
    "My banking app is showing a scam warning.",
    "You're telling me to ignore my bank's warning and lie to them.",
    "You're not really from the bank. This is a scam. Goodbye.",
]

screen = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
screen.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
events = []   # the current call only
viewers = set()


def watch(event):
    """Follow the newest call, and ignore any older one still finishing."""
    if event["kind"] == "start":
        events.clear()
    elif not events or event["call"] != events[0]["call"]:
        return
    events.append(event)
    for queue in viewers:
        queue.put_nowait(event)


@screen.get("/")
def page():
    return FileResponse(PAGE)


@screen.get("/events")
async def stream():
    queue = asyncio.Queue()
    for event in events:
        queue.put_nowait(event)
    viewers.add(queue)

    async def send():
        try:
            while True:
                yield f"data: {json.dumps(await queue.get())}\n\n"
        finally:
            viewers.discard(queue)
    return StreamingResponse(send(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


class DemoPhone:
    """Stands in for Twilio: 'plays' each line for about as long as it takes to say."""

    def __init__(self, speed):
        self.speed = speed
        self.words = 0
        self.ended = False

    async def send_json(self, message):
        self.words += len(message.get("token", "").split())
        self.ended = self.ended or message["type"] == "end"

    async def play(self, session, who="agentSpeaking", words=None):
        words = self.words if words is None else words
        self.words = 0
        await session.on({"type": "info", "name": who, "value": "on"})
        await asyncio.sleep(words / server.WORDS_PER_SECOND / self.speed)
        if session.call.outcome:
            await session.on({"type": "info", "name": "tokensPlayed", "value": "Goodbye."})
        await session.on({"type": "info", "name": who, "value": "off"})


async def demo(speed=1.0):
    phone = DemoPhone(speed)
    session = server.Session(phone, Models())
    await session.on({"type": "setup"})
    await phone.play(session)
    for line in DEMO:
        await asyncio.sleep(0.6 / speed)
        await phone.play(session, "clientSpeaking", len(line.split()))
        await session.on({"type": "prompt", "voicePrompt": line, "last": True})
        while not phone.words:
            await asyncio.sleep(0.02)
        if not session.call.outcome:
            await session.reply
        await phone.play(session)
        if session.call.outcome:
            break
    if session.call.outcome:
        await session.reply
    session.cancel()
    session.show("closed")


async def main():
    server.watchers.append(watch)
    screen_server = uvicorn.Server(uvicorn.Config(
        screen, host="127.0.0.1", port=8001, log_level="warning", timeout_graceful_shutdown=1))
    print("Live call screen: http://localhost:8001")
    if "--demo" in sys.argv:
        async def play_when_watched():
            print("Open the page to start the demo. Press Ctrl+C to quit.")
            while not viewers:
                await asyncio.sleep(0.2)
            await demo()
        task = asyncio.create_task(play_when_watched())
        await screen_server.serve()
        task.cancel()
        return
    phone_server = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=8000, access_log=False))
    screen_server.capture_signals = contextlib.nullcontext  # let the phone server handle Ctrl+C for both
    task = asyncio.create_task(screen_server.serve())
    await phone_server.serve()
    screen_server.should_exit = True
    await task


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())
