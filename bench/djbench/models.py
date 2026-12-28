"""Ask a model to order a set, through any OpenAI-compatible endpoint.

LM Studio (http://localhost:1234/v1) and Ollama (http://localhost:11434/v1)
both speak it. A hosted endpoint works too: put its key in DJBENCH_API_KEY.
"""

from __future__ import annotations

import json
import os
import subprocess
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


# One turn in ChatML, with the model's thinking already closed and empty. The
# template of a ChatML model writes the same when its thinking is off.
ANSWER_NOW = """<|im_start|>user
{content}<|im_end|>
<|im_start|>assistant
<think>

</think>

"""


class ModelError(RuntimeError):
    """The endpoint failed. This is not the model's answer being wrong."""


@dataclass(frozen=True)
class Reply:
    text: str
    seconds: float
    output_tokens: int | None
    timed_out: bool = False
    cut_off: bool = False
    thinking_tokens: int | None = None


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


def problem(text: str, tracks: Sequence[Track]) -> str:
    """Why an answer isn't a valid order, going by its last list of ids."""
    decoder, given = json.JSONDecoder(), None
    for start in (i for i, char in enumerate(text) if char == "["):
        try:
            value, _ = decoder.raw_decode(text[start:])
        except ValueError:
            continue
        if value and all(isinstance(v, str) for v in value):
            given = value
    if given is None:
        return "no list of tracks"
    wanted = {t.id for t in tracks}
    faults = [
        (len(wanted - set(given)), "missing"),
        (len(given) - len(set(given)), "repeated"),
        (len(set(given) - wanted), "made up"),
    ]
    found = [f"{count} {fault}" for count, fault in faults if count]
    return ", ".join(found) or "wrong opener"


def load_alone(model: str, context: int) -> None:
    """Unload every model in LM Studio, then load this one with a single slot.

    The app's defaults can give a model a huge context and four slots, which
    made one of them about 30 times slower.
    """
    command = ["lms", "load", model, "--context-length", str(context), "--parallel", "1", "--yes"]
    try:
        subprocess.run(["lms", "unload", "--all"], capture_output=True, check=False)
        done = subprocess.run(command, capture_output=True, text=True, check=False)
    except OSError as exc:
        raise ModelError(f"can't run LM Studio's lms command: {exc}") from exc
    if done.returncode:
        raise ModelError(f"{model} didn't load. {(done.stderr or done.stdout).strip()[-300:]}")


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
    """One answer. `settings` holds thinking, max_tokens and sampling options.

    `skip_thinking` is for a ChatML model whose thinking LM Studio can't switch
    off: it sends the whole prompt as plain text, past the point of thinking.
    """
    options = {"temperature": 0, "max_tokens": MAX_TOKENS} | (settings or {})
    thinking, max_tokens = options.pop("thinking", None), options.pop("max_tokens")
    skip = options.pop("skip_thinking", False)
    body: dict = {"model": model, **options}
    if thinking:
        url = lm_studio(base_url, "chat")
        body |= {"input": content, "reasoning": thinking, "store": False}
        body["max_output_tokens"] = max_tokens
    elif skip:
        url = base_url.rstrip("/") + "/completions"
        body |= {"prompt": ANSWER_NOW.format(content=content), "max_tokens": max_tokens}
        body["stop"] = ["<|im_end|>", "<|endoftext|>"]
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
            thought = data["stats"].get("reasoning_output_tokens")
            return Reply("\n".join(said), seconds, tokens, False, tokens >= max_tokens, thought)
        choice = data["choices"][0]
        usage = data.get("usage") or {}
        tokens = usage.get("completion_tokens")
        thought = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
        cut_off = choice.get("finish_reason") == "length"
        text = (choice["text"] if skip else choice["message"].get("content")) or ""
        return Reply(text, seconds, tokens, False, cut_off, thought)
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
