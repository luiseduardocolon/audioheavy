# DJ benchmark

**Can an AI model on a laptop put a DJ's set back in order?**

Each contestant gets the tracks of a set that was really played, shuffled, with
only their key, tempo, energy and length. It knows the opener. It has to work
out the rest of the order. Names are held back, because they would test what a
model has read, not how it orders a set.

## Scoring

| Number | Meaning | By chance |
|---|---|---|
| **Transitions** | Share of the DJ's back-to-back transitions the contestant found | Low; depends on set length |
| **Order** | Share of track pairs in the right order | 50% |
| **Surprises** | Transitions found among only those that break the harmonic mixing rule | Low |

A set has no single right order, and a good set can differ from the one that
was played. So a score means little alone. Every report sets it beside three
contestants that need no AI:

- **shuffle:** the average of 200 random orders
- **key-sort:** always the nearest Camelot key next, then the nearest tempo
- **curator:** plans the whole set for the smoothest keys, tempos and energy

A model that can't beat those has learned nothing about the DJ. An answer that
isn't a valid order gets one retry, then scores as a shuffle and is counted.

## Run it on your Mac

1. In LM Studio, load a model and start the local server.
2. From this folder:

```bash
uv run djbench run --model YOUR-MODEL --limit 5   # a quick try
uv run djbench run --model YOUR-MODEL             # every set
```

You can stop a run at any time. Answers are kept in `results/answers.json`, so
the same command carries on, and the quick try counts toward the full run. Add
`--fresh` to ask the same models again. A model gets 10 minutes per answer.

Some models think for thousands of tokens before they answer, and may never
finish. With LM Studio, `--thinking off` makes them answer straight away. An
answer stops at 8,192 tokens, or at `--max-tokens`, and then scores as a
shuffle.

`contestants.toml` holds tuned settings for the models tried so far, under short
names: `djbench run --model qwen4 --latest 20` runs one of them on the 20 newest
shows. Change a setting there and only that contestant is asked again. Add
`--load` to have each model loaded first, alone and with one slot. That unloads
whatever else is open in LM Studio.

Some models have no thinking switch that a request can reach. For those, tick
Reasoning Budget in the model's settings in LM Studio and set it to 0. Where the
app doesn't offer one, `skip_thinking = true` in `contestants.toml` does the
same for models that use the ChatML format. A model may still reason in its answer,
as MiniCPM does. A model
that never finishes its first two answers is left out, with a reminder of this,
and the others still run.

Each report compares every model with every baseline set by set, with a 95%
interval, and says what was wrong with each invalid order. To put reports on the
site's results page: `uv run djbench publish results/ONE.json results/TWO.json`.

For Ollama, add `--base-url http://localhost:11434/v1`. Repeat `--model` to
compare several. Results land in `results/`, with the chip and memory but never
the computer's name.

Any other OpenAI-compatible endpoint works through `--base-url`, with its key in
the `DJBENCH_API_KEY` environment variable. Hosted models can cost money.

## Where the sets come from

[`data/tracklists.json`](../data/tracklists.json) holds published shows in the
order they were played. The benchmark uses the shows whose order comes from the
DJ's own recording, with at least 8 tracks and a key and tempo for at least 90%
of them. Orders typed on Mixcloud, or read from Rekordbox's history, are for the
site only.

To rebuild it from the source files, which stay private:

```bash
uv run djbench prepare --cues FOLDER --library rekordbox.xml --names names.json \
  --corrections corrections.json
```

- `.cue` files give the order. Rekordbox saves one with each recording.
- `names.json` gives track lists from Mixcloud descriptions, for shows whose
  recording has none.
- Other names come from the files' tags, tidied by rules to the same style as
  those lists. `corrections.json` holds the ones rules can't untangle.
- The Rekordbox export gives key and tempo, plus Mixed In Key's energy.

## Limits

- One DJ, one style. This measures how well a model predicts these sets, not
  how good a DJ it is.
- Keys and tempos are Rekordbox's analysis, which is sometimes wrong. Mixed In
  Key disagrees on the key of about 3 tracks in 10.
- The order comes from the recording log, where a track counts when it first
  comes in. Songs on for under 45 seconds are in the file, marked `brief`, and
  the benchmark leaves them out.
