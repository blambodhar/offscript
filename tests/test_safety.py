from src.safety import clean, redact
from src.script import SAFE_LINE


def test_long_numbers_are_removed():
    assert "removed" in redact("it's four one two nine")
    assert redact("I have 200 pounds and two dogs") == "I have 200 pounds and two dogs"


def test_unsafe_lines_are_replaced():
    for bad in ["Read me your card number.", "What's your PIN?", "Go to https://x.test now.", "Send it to 12345678."]:
        assert clean(bad) == SAFE_LINE
    assert clean("*calmly* Take a breath.") == "Take a breath."
