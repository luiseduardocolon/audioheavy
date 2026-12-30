import io
import json
import random
import tomllib
from pathlib import Path

import pytest

from djbench import cli
from djbench.baselines import curator, key_sort, shuffle
from djbench.models import (
    ModelError,
    Reply,
    chat,
    load_alone,
    order,
    parse,
    problem,
    prompt,
    thinking_level,
)
from djbench.music import Track, bpm_distance, in_key, key_distance
from djbench.run import Answers, against, chance, hand_out, load_sets, run_baselines, run_model
from djbench.score import score


def make(*keys, bpm=120):
    return [Track(f"t{i}", key, bpm) for i, key in enumerate(keys)]


@pytest.mark.parametrize(
    ("a", "b", "steps"),
    [("8A", "8A", 0), ("8A", "8B", 1), ("12A", "1A", 1), ("8A", "9B", 2), ("1A", "7A", 6)],
)
def test_key_distance(a, b, steps):
    assert key_distance(a, b) == key_distance(b, a) == steps


def test_unknown_values_stay_unknown():
    assert in_key(Track("a", None, None), Track("b", "8A", 120)) is None
    assert bpm_distance(Track("a", "8A", None), Track("b", "8A", 120)) is None


def test_half_time_is_no_tempo_change():
    assert bpm_distance(Track("a", "8A", 62), Track("b", "8A", 124)) == 0


def test_perfect_and_reversed():
    played = make("1A", "2A", "9A", "9A")
    perfect = score(played, ["t0", "t1", "t2", "t3"])
    assert (perfect.order, perfect.transitions, perfect.surprises) == (1, 1, 1)
    backwards = score(played, ["t0", "t3", "t2", "t1"])
    assert (backwards.order, backwards.transitions, backwards.surprises) == (0, 0, 0)


def test_only_rule_breaks_count_as_surprises():
    played = make("1A", "2A", "9A", "9A")  # 2A to 9A is the one break
    result = score(played, ["t0", "t3", "t1", "t2"])
    assert result.surprises == 1 and result.transitions == pytest.approx(1 / 3)
    assert score(make("1A", "2A", "3A"), ["t0", "t1", "t2"]).surprises is None


@pytest.mark.parametrize("bad", [["t0", "t1"], ["t0", "t1", "t1"], ["t1", "t0", "t2"]])
def test_invalid_orders_are_refused(bad):
    with pytest.raises(ValueError):
        score(make("1A", "2A", "3A"), bad)


def test_shuffle_scores_near_chance():
    result = chance(make(*["8A"] * 20))
    assert result.order == pytest.approx(0.5, abs=0.03)
    assert result.transitions == pytest.approx(1 / 19, abs=0.03)


@pytest.mark.parametrize("orderer", [key_sort, curator])
def test_baselines_follow_the_wheel_and_stay_valid(orderer):
    played = make("1A", "2A", "3A", "4A", "5A")
    dealt = [played[0], *random.Random(3).sample(played[1:], 4)]
    assert orderer(dealt) == ["t0", "t1", "t2", "t3", "t4"]
    rng = random.Random(1)
    keys = [f"{rng.randint(1, 12)}{rng.choice('AB')}" for _ in range(30)] + [None]
    mixed = [Track(f"t{i}", k, rng.choice([None, 118, 124, 90])) for i, k in enumerate(keys)]
    assert sorted(orderer(mixed)) == sorted(t.id for t in mixed)
    assert orderer(mixed)[0] == "t0"


def test_parse_takes_the_last_valid_order():
    tracks = make("1A", "2A", "3A")
    text = 'First ["t0","t1","t2"], no: ```json\n["t0", "t2", "t1"]\n``` [1]'
    assert parse(text, tracks) == ["t0", "t2", "t1"]
    assert parse('["t2","t1","t0"]', tracks) is None  # wrong opener
    assert parse('["t0","t1"]', tracks) is None
    assert parse("[[1], {}]", tracks) is None


def test_prompt_does_not_leak_the_order(tmp_path):
    played = load_sets(write(tmp_path, show=12))["show"]
    ids = [t.id for t in played]
    assert ids != sorted(ids)
    assert prompt(hand_out(played)) == prompt([played[0], *shuffled(played[1:])])


def write(folder, **shows):
    """A track list file with shows of the given lengths."""
    data = {
        slug: {
            "order_from": "recording",
            "tracks": [
                {"name": "Secret", "key": f"{n % 12 + 1}A", "bpm": 120, "seconds": 300, "energy": 6}
                for n in range(length)
            ],
        }
        for slug, length in shows.items()
    }
    path = folder / "tracklists.json"
    path.write_text(json.dumps({"shows": data}))
    return path


def test_short_or_patchy_shows_are_left_out(tmp_path):
    path = write(tmp_path, good=10, short=7, patchy=10)
    data = json.loads(path.read_text())
    for row in data["shows"]["patchy"]["tracks"][:2]:
        row["key"] = None
    path.write_text(json.dumps(data))
    assert list(load_sets(path)) == ["good"]


def test_brief_songs_are_not_scored(tmp_path):
    path = write(tmp_path, show=9)
    data = json.loads(path.read_text())
    data["shows"]["show"]["tracks"][3]["brief"] = True
    path.write_text(json.dumps(data))
    assert len(load_sets(path)["show"]) == 8


def test_prompt_shows_energy_and_no_names(tmp_path):
    text = prompt(hand_out(load_sets(write(tmp_path, show=8))["show"]))
    assert (
        "| 6 | 5:00" in text and "Secret" not in text and "show" not in text.split("Reply")[0][:9]
    )


def shuffled(tracks):
    return random.Random(5).sample(tracks, len(tracks))


def test_one_retry_then_invalid():
    asked = []

    def ask(content):
        asked.append(content)
        return Reply("no idea", 1.0, 10)

    result, replies = order(make("1A", "2A", "3A"), ask)
    assert result is None and len(replies) == 2 and "Try again" in asked[1]


def test_invalid_answers_score_as_chance():
    sets = {"s01": make("1A", "2A", "3A", "9A")}
    row = run_model("m", sets, lambda _: Reply("?", 2.0, 10), log=lambda _: None)
    assert (
        row["invalid"] == {"s01": "no list of tracks"}
        and row["transitions"] == run_baselines(sets)[0]["transitions"]
    )
    assert row["output_tokens_per_second"] == 5.0


def test_shuffle_keeps_opener():
    assert shuffle(make("1A", "2A", "3A"), 4)[0] == "t0"


def test_cli_saves_results(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "chat", lambda *_: Reply("[]", 1.0, None))
    argv = ["--sets", str(write(tmp_path, a=8, b=9)), "run", "--model", "tiny"]
    assert cli.main([*argv, "--limit", "1", "--out", str(tmp_path / "out")]) == 0
    saved = json.loads(next((tmp_path / "out").glob("20*.json")).read_text())
    assert [c["name"] for c in saved["contestants"]] == ["shuffle", "key-sort", "curator", "tiny"]
    assert saved["sets"] == 1 and saved["partial"] is True
    assert "tiny" in capsys.readouterr().out


def test_a_stopped_run_carries_on(tmp_path):
    sets = {name: make("8A", "9A", "10A", "11A") for name in ("one", "two")}
    sets["two"] = make("1A", "2A", "3A", "4A")
    asked = []

    def ask(content, fail_on=None):
        asked.append(content)
        if len(asked) == fail_on:
            raise ModelError("server went away")
        return Reply('["t0", "t1", "t2", "t3"]', 1.0, 10)

    path = tmp_path / "answers.json"
    with pytest.raises(ModelError):
        run_model(
            "m", sets, lambda c: ask(c, 2), log=lambda _: None, answers=Answers(path), source="u"
        )
    row = run_model("m", sets, ask, log=lambda _: None, answers=Answers(path), source="u")
    assert row["transitions"] == 1 and len(asked) == 3
    # Another model or address never gets these answers.
    run_model("other", sets, ask, log=lambda _: None, answers=Answers(path), source="u")
    assert len(asked) == 5


def test_no_answer_in_time_is_not_asked_twice():
    sets, asked = {"one": make("8A", "9A", "10A", "11A")}, []

    def slow(content):
        asked.append(content)
        return Reply("", 600.0, None, timed_out=True)

    lines = []
    row = run_model("m", sets, slow, log=lines.append)
    assert row["invalid"] == {"one": "no answer in time"} and len(asked) == 1
    assert "no answer in time" in lines[0]


def test_chat_reports_a_timeout(monkeypatch):
    def urlopen(*args, **kwargs):
        raise TimeoutError

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    assert chat("http://localhost:1/v1", "m", "hi").timed_out


@pytest.mark.parametrize(
    ("thinking", "path", "answer"),
    [
        (
            None,
            "/v1/chat/completions",
            {
                "choices": [{"message": {"content": "hi"}, "finish_reason": "length"}],
                "usage": {"completion_tokens": 9},
            },
        ),
        (
            "off",
            "/api/v1/chat",
            {
                "output": [
                    {"type": "reasoning", "content": "hmm"},
                    {"type": "message", "content": "hi"},
                ],
                "stats": {"total_output_tokens": 9},
            },
        ),
    ],
)
def test_chat_speaks_both_apis(monkeypatch, thinking, path, answer):
    seen = {}

    def urlopen(request, timeout):
        seen.update(url=request.full_url, body=json.loads(request.data))
        return io.BytesIO(json.dumps(answer).encode())

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    reply = chat(
        "http://localhost:1234/v1",
        "m",
        "order",
        {"thinking": thinking, "max_tokens": 9, "top_k": 20},
    )
    assert seen["url"] == f"http://localhost:1234{path}"
    assert seen["body"].get("reasoning") == thinking and seen["body"]["temperature"] == 0
    assert seen["body"]["top_k"] == 20
    assert (reply.text, reply.output_tokens, reply.cut_off) == ("hi", 9, True)


def test_thinking_can_be_skipped_in_the_prompt(monkeypatch):
    seen = {}

    def call(url, body, timeout):
        seen.update(url=url, **body)
        return {"choices": [{"text": '["t0"]', "finish_reason": "stop"}]}, 1.0

    monkeypatch.setattr("djbench.models.call", call)
    reply = chat("http://localhost:1234/v1", "m", "order", {"skip_thinking": True, "top_k": 9})
    assert seen["url"].endswith("/v1/completions") and seen["top_k"] == 9
    assert seen["prompt"].startswith("<|im_start|>user\norder<|im_end|>")
    assert seen["prompt"].endswith("<think>\n\n</think>\n\n") and "skip_thinking" not in seen
    assert (reply.text, reply.cut_off) == ('["t0"]', False)


def test_an_endless_answer_is_not_asked_twice():
    sets, lines = {"one": make("8A", "9A", "10A", "11A")}, []
    row = run_model("m", sets, lambda _: Reply("", 9.0, 8192, cut_off=True), log=lines.append)
    assert row["invalid"] == {"one": "answer never ended"} and row["seconds"] == 9
    assert "answer never ended" in lines[0]


def fake_lm_studio(monkeypatch, offered):
    model = {"key": "maker/m", "capabilities": {"reasoning": {"allowed_options": offered}}}
    if offered is None:
        model["capabilities"] = {}
    monkeypatch.setattr("djbench.models.call", lambda *_, **__: ({"models": [model]}, 0.1))


def test_thinking_takes_the_first_level_offered(monkeypatch):
    fake_lm_studio(monkeypatch, ["low", "high"])
    assert thinking_level("u", "maker/m", ["off", "low"]) == "low"
    with pytest.raises(ModelError, match="It offers low, high"):
        thinking_level("u", "maker/m", ["off"])
    with pytest.raises(ModelError, match="doesn't list"):
        thinking_level("u", "typo", ["off"])
    fake_lm_studio(monkeypatch, None)
    assert thinking_level("u", "maker/m", ["off"]) is None


def test_contestants_run_the_newest_sets(tmp_path, monkeypatch):
    fake_lm_studio(monkeypatch, ["off", "on"])
    sets = write(tmp_path, old=8, new=8, middle=8)
    dates = {"old": "2024-01-01", "new": "2025-03-01", "middle": "2025-01-01"}
    mixes = [{"slug": slug, "published": day} for slug, day in dates.items()]
    sets.with_name("mixes.json").write_text(json.dumps({"mixes": mixes}))
    toml = tmp_path / "c.toml"
    toml.write_text('[quick]\nmodel = "maker/m"\nthinking = ["off"]\ntop_k = 20\n')
    asked = []
    monkeypatch.setattr(cli, "chat", lambda *a: asked.append(a) or Reply("[]", 1.0, None))
    out = tmp_path / "out"
    argv = ["--sets", str(sets), "run", "--model", "quick", "--latest", "2"]
    assert cli.main([*argv, "--contestants", str(toml), "--out", str(out)]) == 0
    saved = json.loads(next(out.glob("20*.json")).read_text())
    assert list(saved["contestants"][-1]["per_set"]) == ["new", "middle"]
    assert saved["contestants"][-1]["name"] == "quick"
    assert asked[0][1] == "maker/m" and asked[0][3] == {"thinking": "off", "top_k": 20}


def test_the_listed_contestants_are_valid():
    listed = tomllib.loads((Path(__file__).parents[1] / "contestants.toml").read_text())
    known = {"model", "thinking", "temperature", "top_p", "top_k", "min_p", "repeat_penalty"}
    known |= {"skip_thinking", "label", "app", "context", "max_tokens"}
    assert all(c["model"] and set(c) <= known for c in listed.values())


def test_a_wrong_answer_says_what_is_wrong():
    tracks = make("1A", "2A", "3A")
    assert problem("sorry", tracks) == "no list of tracks"
    assert problem('["t0", "t1"]', tracks) == "1 missing"
    assert problem('["t0", "t1", "t1", "t9"]', tracks) == "1 missing, 1 repeated, 1 made up"
    assert problem('["t1", "t0", "t2"]', tracks) == "wrong opener"


def test_a_model_that_never_finishes_is_given_up_on(tmp_path):
    sets = {name: make("8A", "9A", key, "11A") for name, key in (("a", "1A"), ("b", "2A"))}
    sets["c"] = make("1A", "2A", "3A", "4A")
    answers = Answers(tmp_path / "answers.json")
    with pytest.raises(ModelError, match="Reasoning Budget"):
        run_model("m", sets, lambda _: Reply("", 9, 99, cut_off=True), lambda _: None, answers)
    # Nothing is kept, so the same command asks again once the setting is changed.
    assert json.loads((tmp_path / "answers.json").read_text()) == {}


def test_fresh_asks_again_and_keeps_the_other_models(tmp_path):
    sets, asked, path = {"one": make("8A", "9A", "10A")}, [], tmp_path / "answers.json"

    def ask(content):
        asked.append(content)
        return Reply('["t0", "t1", "t2"]', 1.0, 10)

    for name, fresh in (("m", False), ("other", False), ("m", False), ("m", True)):
        run_model(name, sets, ask, lambda _: None, Answers(path, fresh))
    assert len(asked) == 3 and len(json.loads(path.read_text())) == 2


def test_against_compares_set_by_set():
    def row(*values):
        return {"per_set": {str(n): {"transitions": v} for n, v in enumerate(values)}}

    gap = against(row(0.3, 0.5, 0.2), row(0.2, 0.4, 0.1))
    assert gap["difference"] == pytest.approx(0.1)
    assert gap["interval_95"] == pytest.approx([0.1, 0.1])


def test_loading_reports_why_it_failed(monkeypatch):
    ran = []

    class Done:
        returncode, stdout, stderr = 1, "", "not enough memory"

    monkeypatch.setattr("subprocess.run", lambda args, **_: ran.append(args) or Done)
    with pytest.raises(ModelError, match="not enough memory"):
        load_alone("maker/m", 8192)
    assert ran[0] == ["lms", "unload", "--all"] and "8192" in ran[1]


def test_one_bad_contestant_does_not_stop_the_rest(tmp_path, monkeypatch, capsys):
    def ask(_, model, *__):
        if model == "broken":
            raise ModelError("server says no")
        return Reply("[]", 1.0, None)

    monkeypatch.setattr(cli, "chat", ask)
    argv = ["--sets", str(write(tmp_path, a=8)), "run", "--model", "broken", "--model", "fine"]
    assert cli.main([*argv, "--out", str(tmp_path / "out")]) == 1
    saved = json.loads(next((tmp_path / "out").glob("20*.json")).read_text())
    assert saved["contestants"][-1]["name"] == "fine"
    assert set(saved["contestants"][-1]["against"]) == {"shuffle", "key-sort", "curator"}
    assert "server says no" in capsys.readouterr().err
    report, page = next((tmp_path / "out").glob("20*.json")), tmp_path / "page.json"
    assert cli.main(["publish", str(report), "--page", str(page)]) == 0
    row = json.loads(page.read_text())["runs"][0]["contestants"][-1]
    assert row["label"] == "fine" and row["invalid"] == 1
    assert row["against_key_sort"]["difference"] <= 0
