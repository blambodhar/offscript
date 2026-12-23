"""Keep personal details out of the game, in both directions."""
import re

from src.script import SAFE_LINE

NUMBER_WORD = r"(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)"
DIGITS = re.compile(rf"\d(?:[\s-]?\d){{3,}}|\b{NUMBER_WORD}(?:[\s,-]+{NUMBER_WORD}){{3,}}\b", re.I)
UNSAFE = re.compile(
    r"https?:|www\.|\d(?:[\s-]?\d){5,}|\b(pin|password|passcode|cvv|security code|one[- ]time code|"
    r"card number|account number|sort code|social security|date of birth|home address)\b", re.I)


def redact(text):
    """Remove long runs of digits, typed or spoken, before any model sees them."""
    return DIGITS.sub("[number removed]", text)


def clean(sentence):
    """Strip stage directions, and replace any line that asks for or gives out sensitive details."""
    sentence = re.sub(r"\*[^*]*\*|[*_#]", "", sentence).strip()
    return SAFE_LINE if UNSAFE.search(sentence) else sentence
