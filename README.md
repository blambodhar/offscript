# Offscript

Scammers follow a script. Offscript is a practice scam call: an AI con artist tries to talk you into
moving pretend money, and you win by getting out. It then tells you which tactics it used.

## Try it in the terminal

    uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt pytest pytest-asyncio httpx
    cp .env.example .env   # then add your ANTHROPIC_API_KEY
    .venv/bin/python play.py

## Take phone calls

Add `TWILIO_AUTH_TOKEN` and `PUBLIC_HOST` (your public hostname, without `https://`) to `.env`, then:

    .venv/bin/uvicorn server:app --port 8000

Point the Twilio number's incoming-call webhook to `https://PUBLIC_HOST/voice` (HTTP POST).

## How it works

- `server.py` connects Twilio Conversation Relay to the game.
- `engine.py` owns the rules, safety checks, ending and debrief.
- `models.py` calls the models. Claude Sonnet 5.6 speaks as the con artist and Claude Haiku 5.5 referees.
  If Claude fails or is slow to start, an OpenAI model takes over.
- `stories.py` describes the tactics.
- `simulate.py` has AI callers play full calls and tests the referee. It uses paid API calls.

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
