"""Connect phone calls to the game through Twilio Conversation Relay."""
import asyncio
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import Connect, VoiceResponse

from src.game import Call
from src.models import Models
from src.safety import redact
from src.script import NUDGE

load_dotenv()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

WORDS_PER_SECOND = 2.5
SILENCE_SECONDS = 9
HANG_UP_SECONDS = 15  # further silence after the nudge
MAX_CALL_SECONDS = 420


watchers = []  # tools/live.py adds one to show a call on screen; always empty on the hosted server


def host():
    # Render sets RENDER_EXTERNAL_HOSTNAME itself; elsewhere, set PUBLIC_HOST.
    name = os.getenv("PUBLIC_HOST") or os.environ["RENDER_EXTERNAL_HOSTNAME"]
    return name.removeprefix("https://").rstrip("/")


def signed(url, params, signature):
    return RequestValidator(os.environ["TWILIO_AUTH_TOKEN"]).validate(url, params, signature or "")


def speaking_time(text):
    return len(text.split()) / WORDS_PER_SECOND


@app.api_route("/", methods=["GET", "HEAD"])
def home():
    return FileResponse(Path(__file__).with_name("home.html"))


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/voice")
async def voice(request: Request):
    params = dict(await request.form())
    if not signed(f"https://{host()}/voice", params, request.headers.get("x-twilio-signature")):
        raise HTTPException(403)
    response = VoiceResponse()
    connect = Connect()
    connect.conversation_relay(url=f"wss://{host()}/relay", tts_language="en-GB", transcription_language="en-US",
                               interrupt_sensitivity="medium", ignore_backchannel=True,
                               events="speaker-events tokens-played")
    response.append(connect)
    return Response(str(response), media_type="text/xml")


class Session:
    """One phone call: turns Relay messages into game turns, and game lines into speech."""

    def __init__(self, socket, models):
        self.socket = socket
        self.call = Call(models)
        self.reply = None
        self.silence = None
        self.quiet_at = time.monotonic()  # when we expect current speech to finish playing
        self.playback_known = False  # Twilio is sending playback events
        self.heard = True  # the caller heard some of our latest reply
        self.talking = set()  # who is speaking now, according to Twilio
        self.goodbye_played = False
        self.finished = asyncio.Event()  # Twilio says the debrief has finished playing
        self.new_line = True

    def show(self, kind, **data):
        for watch in watchers:
            watch({"call": id(self), "kind": kind, **data})

    async def say(self, text, last=False, interruptible=True):
        self.quiet_at = max(self.quiet_at, time.monotonic()) + speaking_time(text)
        if text:
            self.show("line", who="daniel" if interruptible else "offscript", text=text, new=self.new_line)
        self.new_line = last
        await self.socket.send_json({"type": "text", "token": text + " " if text else "",
                                     "last": last, "interruptible": interruptible})

    async def run(self):
        try:
            async with asyncio.timeout(MAX_CALL_SECONDS):
                while True:
                    await self.on(await self.socket.receive_json())
        except TimeoutError:
            await self.socket.send_json({"type": "end"})
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            print("[closed]")
            self.show("closed")
            for task in (self.reply, self.silence):
                if task:
                    task.cancel()

    async def on(self, message):
        kind = message.get("type")
        if kind == "setup":
            print("[call started]")
            self.show("start")
            notice, opening = self.call.start()
            await self.say(notice, last=True, interruptible=False)
            await self.say(opening, last=True)
            self.watch_silence()
        elif kind == "error":
            print("[relay error]", message.get("description"))
        elif kind == "info":  # playback events: Daniel's words and who is speaking
            self.on_playback(message.get("name"), str(message.get("value", "")))
        elif kind not in ("prompt", "interrupt", "dtmf"):
            print("[relay] unfamiliar message:", kind, sorted(message))
        elif self.call.outcome:
            return  # let the debrief play in full
        elif kind == "interrupt":
            self.cancel()
            self.quiet_at = time.monotonic()
            self.call.interrupted(message.get("utteranceUntilInterrupt", ""))
            self.show("cut", heard=message.get("utteranceUntilInterrupt", ""))
            self.watch_silence()
        elif kind == "prompt" and message.get("last", True) and message.get("voicePrompt", "").strip():
            self.cancel()
            if self.playback_known and not self.heard:
                self.call.unheard()
                self.show("unheard")
            self.heard = False
            self.new_line = True
            self.show("line", who="caller", text=redact(message["voicePrompt"].strip()), new=True)
            self.reply = asyncio.create_task(self.answer(message["voicePrompt"]))
            self.reply.add_done_callback(self.report)

    def on_playback(self, name, value):
        print(f"[playback] {name}: {value[:160]}")
        if name in ("agentSpeaking", "clientSpeaking"):
            (self.talking.add if value == "on" else self.talking.discard)(name)
            self.show("talking", who=sorted(self.talking))
        if name == "agentSpeaking" and value == "on":
            self.playback_known = self.heard = True
        if self.call.outcome:
            if name == "tokensPlayed" and "Goodbye" in value:
                self.goodbye_played = True
            elif name == "agentSpeaking" and value == "off" and self.goodbye_played:
                self.finished.set()
        elif self.talking:
            if self.silence:
                self.silence.cancel()
        elif value == "off" and (self.reply is None or self.reply.done()):
            self.quiet_at = time.monotonic()
            self.watch_silence()

    def cancel(self):
        for task in (self.reply, self.silence):
            if task:
                task.cancel()

    def report(self, task):
        if task.cancelled():
            if not self.call.outcome:
                print("[turn cut off] caller spoke again or hung up")
        elif task.exception():
            print(f"[turn error] {type(task.exception()).__name__}")

    async def answer(self, text):
        start, first, debrief = time.monotonic(), True, []
        async for line in self.call.hear(text):
            if first:
                delay = time.monotonic() - start
                print(f"[turn {self.call.turns}] first sentence after {delay:.2f}s")
                self.show("score", used=self.call.tactics[:], spotted=self.call.spotted[:], delay=round(delay, 1))
                first = False
            if self.call.outcome:
                debrief.append(line)
            else:
                await self.say(line)
        if self.call.outcome:
            # One complete message, sent the same way as the opening notice.
            await self.say(" ".join(debrief), last=True, interruptible=False)
            print(f"[ended] {self.call.outcome} after {self.call.turns} turns")
            self.show("ended", outcome=self.call.outcome)
            await self.hang_up()
        else:
            await self.say("", last=True)
            self.watch_silence()

    async def hang_up(self):
        try:  # the estimate is only a fallback in case Twilio's event never comes
            await asyncio.wait_for(self.finished.wait(), max(0, self.quiet_at - time.monotonic()) + 2)
            await asyncio.sleep(0.5)
        except TimeoutError:
            pass
        await self.socket.send_json({"type": "end"})

    def watch_silence(self):
        if self.silence:
            self.silence.cancel()
        self.silence = asyncio.create_task(self.handle_silence())

    async def handle_silence(self):
        await asyncio.sleep(max(0, self.quiet_at - time.monotonic()) + SILENCE_SECONDS)
        print("[silence] asking if the caller is still there")
        await self.say(NUDGE, last=True)
        await asyncio.sleep(speaking_time(NUDGE) + HANG_UP_SECONDS)
        print("[silence] ending the call")
        await self.answer("stop the game")


@app.websocket("/relay")
async def relay(socket: WebSocket):
    # Twilio doesn't document which scheme it signs for sockets, so accept either.
    signature = socket.headers.get("x-twilio-signature")
    if not any(signed(f"{scheme}://{host()}/relay", {}, signature) for scheme in ("wss", "https")):
        print("[relay] rejected: bad signature")
        await socket.close(1008)
        return
    await socket.accept()
    await Session(socket, Models()).run()
