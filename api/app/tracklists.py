"""Read a track list out of a show's Mixcloud description.

Names are kept as written there. Most descriptions are only a blurb, so this
returns nothing unless the text clearly is a list.
"""

from __future__ import annotations

import re

NUMBERED = re.compile(r"^\s*(\d{1,2})[.)]?\s+(?=\S)")
NOT_A_TRACK = re.compile(r"https?://|@\w|available (via|on)|^happy |^follow ", re.IGNORECASE)
MIN_LINES = 6


def _numbers_inline(text: str) -> list[str]:
    """Split "1 A - B 2 C - D 3 ..." where the numbers count up from 1."""
    parts, start, wanted = [], None, 1
    for match in re.finditer(r"(?:^|\s)(\d{1,2})[.)]?\s+(?=\S)", text):
        number = int(match[1])
        # A list may repeat a number by mistake, but never jumps.
        if number == wanted or (wanted > 1 and number == wanted - 1):
            if start is not None:
                parts.append(text[start : match.start()])
            start, wanted = match.end(), number + 1
    if start is not None:
        parts.append(text[start:])
    return parts


def parse_description(text: str) -> list[str]:
    """Track names in order, or an empty list when there is no list."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    lines = [line for line in lines if not NOT_A_TRACK.search(line)]
    numbered = [line for line in lines if NUMBERED.match(line)]
    if len(numbered) >= MIN_LINES:
        names = [NUMBERED.sub("", line, count=1) for line in numbered]
    elif lines and len(inline := _numbers_inline(lines[0])) >= MIN_LINES:
        names = inline
    elif len(lines) >= MIN_LINES and all(line.count(" - ") <= 2 for line in lines):
        names = lines
    else:
        return []
    return [re.sub(r"\s+", " ", name).strip(" -") for name in names]
