"""Ask a model to order a set, through any OpenAI-compatible endpoint.

LM Studio (http://localhost:1234/v1) and Ollama (http://localhost:11434/v1)
both speak it. A hosted endpoint works too: put its key in DJBENCH_API_KEY.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .music import Track

MAX_TOKENS = 8192  # a good answer needs under 200; a loop would never end

PROMPT = """You are a house DJ putting a set in order. Below are the tracks, \
shuffled, with Camelot key, \
tempo, energy from 1 to 10 and length. The set opens with {opener}.

{table}

Order all {count} tracks the way a skilled DJ would play them, opener first. \
Reply with only a JSON array of the track ids, each used exactly once."""


class ModelError(RuntimeError):
    """The endpoint failed. This is not the model's answer being wrong."""


@dataclass(frozen=True)
class Reply:
    text: str
    seconds: float
    output_tokens: int | None
    timed_out: bool = False
    cut_off: bool = False


def prompt(tracks: Sequence[Track]) -> str:
    """`tracks` must already be shuffled; the opener comes first."""
    rows = ["id | key | bpm | energy | length"]
    for t in sorted(tracks, key=lambda t: t.id):
        length = f"{t.seconds // 60}:{t.seconds % 60:02d}" if t.seconds else "?"
        rows.append(f"{t.id} | {t.key or '?'} | {t.bpm or '?'} | {t.energy or '?'} | {length}")
    return PROMPT.format(opener=tracks[0].id, table="\n".join(rows), count=len(tracks))


def parse(text: str, tracks: Sequence[Track]) -> list[str] | None:
    """The last JSON array in the reply that is a valid order, else None."""
    wanted = sorted(t.id for t in tracks)
    decoder, found = json.JSONDecoder(), None
    for start in (i for i, char in enumerate(text) if char == "["):
        try:
            value, _ = decoder.raw_decode(text[start:])
        except ValueError:
            continue
        if not all(isinstance(v, str) for v in value) or sorted(value) != wanted:
            continue
        if value[0] == tracks[0].id:
            found = value
    return found


def call(url: str, body: dict | None = None, timeout: float = 600) -> tuple[dict | None, float]:
    """The endpoint's JSON and how long it took. None means it ran out of time."""
    headers = {"Content-Type": "application/json"}
    if key := os.environ.get("DJBENCH_API_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(url, json.dumps(body).encode() if body else None, headers)
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response), time.perf_counter() - start
    except TimeoutError:
        return None, time.perf_counter() - start
    except urllib.error.HTTPError as exc:
        reason = exc.read().decode("utf-8", "replace")[:300]
        raise ModelError(f"{url}: {exc}. {reason}") from exc
    except (OSError, ValueError) as exc:
        raise ModelError(f"{url}: {exc}") from exc


def lm_studio(base_url: str, path: str) -> str:
    """An address in LM Studio's own API, which can set how much a model thinks."""
    return base_url.rstrip("/").removesuffix("/v1") + "/api/v1/" + path


def thinking_level(base_url: str, model: str, wanted: Sequence[str]) -> str | None:
    """The first wanted level the model offers, or None if it can't be set."""
    data, _ = call(lm_studio(base_url, "models"), timeout=30)
    found = {m.get("key"): m for m in (data or {}).get("models", [])}
    if model not in found:
        raise ModelError(f"LM Studio doesn't list {model}. It has: {', '.join(map(str, found))}")
    offered = ((found[model].get("capabilities") or {}).get("reasoning") or {}).get(
        "allowed_options"
    )
    if not offered:
        return None
    for level in wanted:
        if level in offered:
            return level
    raise ModelError(f"{model} can't think at {'/'.join(wanted)}. It offers {', '.join(offered)}")


def chat(
    base_url: str, model: str, content: str, settings: dict | None = None, timeout: float = 600
) -> Reply:
    """One answer. `settings` holds thinking, max_tokens and sampling options."""
    options = {"temperature": 0, "max_tokens": MAX_TOKENS} | (settings or {})
    thinking, max_tokens = options.pop("thinking", None), options.pop("max_tokens")
    body: dict = {"model": model, **options}
    if thinking:
        url = lm_studio(base_url, "chat")
        body |= {"input": content, "reasoning": thinking, "store": False}
        body["max_output_tokens"] = max_tokens
    else:
        url = base_url.rstrip("/") + "/chat/completions"
        body |= {"messages": [{"role": "user", "content": content}], "max_tokens": max_tokens}
    data, seconds = call(url, body, timeout)
    if data is None:
        return Reply("", seconds, None, timed_out=True)
    try:
        if thinking:
            said = [item["content"] for item in data["output"] if item["type"] == "message"]
            tokens = data["stats"]["total_output_tokens"]
            return Reply("\n".join(said), seconds, tokens, cut_off=tokens >= max_tokens)
        choice = data["choices"][0]
        tokens = (data.get("usage") or {}).get("completion_tokens")
        cut_off = choice.get("finish_reason") == "length"
        return Reply(choice["message"].get("content") or "", seconds, tokens, cut_off=cut_off)
    except (KeyError, IndexError, TypeError) as exc:
        raise ModelError(f"{model} at {url}: unexpected answer, {exc!r}") from exc


def order(
    tracks: Sequence[Track], ask: Callable[[str], Reply]
) -> tuple[list[str] | None, list[Reply]]:
    """One try, and one more if the answer isn't a valid order.

    An answer that ran out of time or tokens is final.
    """
    replies = [ask(prompt(tracks))]
    result = parse(replies[0].text, tracks)
    if result is None and not (replies[0].timed_out or replies[0].cut_off):
        nudge = "\n\nYour last answer was not a JSON array with every id exactly once. Try again."
        replies.append(ask(prompt(tracks) + nudge))
        result = parse(replies[1].text, tracks)
    return result, replies
