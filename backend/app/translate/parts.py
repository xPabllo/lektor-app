"""Split source text without discarding punctuation, numbers or repeated sentences."""

import re
from collections.abc import Sequence

_BREAK = re.compile(r"""[.!?…]+["'”’»)]*(?=\s)|[。！？]+[」』”’)]*|[\r\n]+""")
_ABBREVIATION = re.compile(
    r"(?<!\w)(?:[A-Za-z]|(?:\w\.)+\w|Mr|Mrs|Ms|Dr|Prof|Sr|Jr|St|np|tj|m\.in)\.$",
    re.IGNORECASE,
)


def sentences(text: str) -> list[str]:
    parts = []
    start = 0
    for boundary in _BREAK.finditer(text):
        part = text[start : boundary.end()].strip()
        if boundary.group() == "." and _ABBREVIATION.search(part):
            continue
        if part:
            parts.append(part)
        start = boundary.end()
    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def combine(parts: Sequence[str], expected: int, target: str) -> str:
    if len(parts) != expected or any(not part.strip() for part in parts):
        raise ValueError(
            "Tłumacz nie zwrócił wszystkich zdań. Ponów tłumaczenie lub wybierz innego dostawcę."
        )
    separator = "" if target in {"ja", "zh"} else " "
    return separator.join(part.strip() for part in parts)
