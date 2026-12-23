"""Play a call in the terminal: .venv/bin/python -m tools.play"""
import asyncio

from dotenv import load_dotenv

from src.game import Call
from src.models import Models


async def main():
    call = Call(Models())
    print("\n".join(call.start()))
    while not call.outcome:
        try:
            text = (await asyncio.to_thread(input, "\nYou: ")).strip()
        except EOFError:
            break
        if text:
            async for line in call.hear(text):
                print("  ", line)


if __name__ == "__main__":
    load_dotenv()
    asyncio.run(main())
