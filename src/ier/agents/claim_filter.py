"""Guard against 'benefit' claims that actually report a loss or a negative figure."""
import re

_BRACKET_NEG = re.compile(r"\(\s*\d[\d,]*(?:\.\d+)?\s*\)")          # (3.48)
_MINUS_NUM = re.compile(r"(?<![\w])[-−–]₹?\d")                  # -12.5, −12
_LOSS_WORDS = re.compile(r"\b(net loss|loss of|losses of|loss for|reported a loss|negative (?:eps|earnings|profit|cash flow|net worth))\b", re.I)


def is_false_benefit(text: str) -> bool:
    t = text or ""
    return bool(_BRACKET_NEG.search(t) or _MINUS_NUM.search(t) or _LOSS_WORDS.search(t))


def clean_benefits(items: list) -> list:
    """Drop false benefits; items may be dicts (with "text") or bare strings."""
    def text(i) -> str:
        return i.get("text", "") if isinstance(i, dict) else str(i)
    return [i for i in items if not is_false_benefit(text(i))]
