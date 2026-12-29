# Offscript

Scammers follow a script. Offscript is a practice scam call: an AI con artist tries to talk you into
moving pretend money, and you win by getting out. It then tells you
which tactics it used and scores how many you called out.

## Try it in the terminal

    uv venv .venv && uv pip install --python .venv/bin/python -r requirements-dev.txt
    cp .env.example .env   # then add your ANTHROPIC_API_KEY
    .venv/bin/python -m tools.play

## Take phone calls

Add `TWILIO_AUTH_TOKEN` and `PUBLIC_HOST` (your public hostname, without `https://`) to `.env`, then:

    .venv/bin/uvicorn src.server:app --port 8000

Point the Twilio number's incoming-call webhook to `https://PUBLIC_HOST/voice` (HTTP POST).

### Watch a call on screen

    .venv/bin/python -m tools.live --demo   # scripted caller, no phone needed
    .venv/bin/python -m tools.live          # real calls, instead of the uvicorn command above

Then open http://localhost:8001. It shows both sides of the current call, which stays in memory and is never saved.

### Host it

`render.yaml` sets up an always-on server on [Render](https://render.com). Create a Blueprint from this
repository and enter the three secret keys when asked. Then point the Twilio webhook to
`https://YOUR-SERVICE.onrender.com/voice`. Render supplies the hostname, so `PUBLIC_HOST` isn't needed.

## Record a call

With `tools.live` running, `.venv/bin/python -m tools.record` films the live screen in 1080p and records the call
from this computer's microphone, so put the phone on speaker nearby. It stops when the call ends and saves an MP4 in
`recordings/`, which Git ignores. It needs ffmpeg and, once, `.venv/bin/playwright install chromium`.

## How it works

    caller <-> Twilio Conversation Relay <-> server.py <-> game.py <-> models.py <-> Claude (or OpenAI)

| Path | What it does |
|---|---|
| `src/server.py` | Connects phone calls: Twilio messages, interruptions, silence, hanging up |
| `src/home.html` | The public page with the phone number and how to play |
| `src/game.py` | Runs one call: turns, endings and the debrief |
| `src/script.py` | All spoken lines, prompts and tactics |
| `src/safety.py` | Removes long numbers from callers' speech and blocks unsafe lines |
| `src/models.py` | Claude Sonnet 5.6 speaks, Claude Haiku 5.5 referees, and an OpenAI model is the backup |
| `tools/play.py` | Play in the terminal |
| `tools/live.py` | Show a call on screen as it happens, on this computer only |
| `tools/simulate.py` | AI callers play full calls and test the referee (paid API calls) |
| `tests/` | Offline tests that need no keys |

## Test

    .venv/bin/python -m pytest -q

## Safety

- Every call starts by saying it is a practice call with an AI.
- Long numbers are removed from what the caller says before it reaches a model.
- Lines that ask for codes, card numbers or similar details are replaced before they are spoken.
- Saying "stop the game" ends the call without involving a model.

Educational prototype, not financial advice. The bank and all characters are invented.

## AI assistance

Built with significant assistance from Claude for research, planning, code and dialogue design.

## License

MIT. See `LICENSE`.
