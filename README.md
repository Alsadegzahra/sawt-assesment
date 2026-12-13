# Sawt challenge: Arabic restaurant voice agent

A phone agent for a restaurant that speaks Saudi Arabic. A caller can order (delivery or
pickup), change their mind, ask questions, complain or ask for a human, and finish the
order with a read-back and an order ID.

Pipeline: Arabic audio → STT → agent (LLM + tools + order state) → pronunciation prep → TTS → Arabic audio.
It runs from the command line on audio files or typed text. There is no phone line or UI.

- How it works and why: [DESIGN.md](DESIGN.md)
- Model choices for Arabic: [EVALUATION.md](EVALUATION.md)
- Working notes, one file per feature: [design/](design/)

## Setup

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/) (`brew install uv` on macOS).

```bash
uv sync
cp .env.example .env
```

Then fill in `.env`:

| Setting | Needed for |
|---|---|
| `OPENAI_API_KEY` | always (the LLM; OpenAI STT/TTS) |
| `ELEVENLABS_API_KEY` | only if `STT_PROVIDER` or `TTS_PROVIDER` is `elevenlabs` |

The other settings have working defaults (see the comments in `.env.example`):
`LLM_MODEL` (default `gpt-6.2-sol`), `LLM_REASONING_EFFORT` (default `low`),
`STT_PROVIDER` / `TTS_PROVIDER` (`openai` or `elevenlabs`), `MOCK_TIME` (e.g. `03:00` to
make the branches closed), `MOCK_CALLER_ID`. `.env` is gitignored; never commit it.

## Run

**Offline tests** (free, no API calls, about 1 second):
```bash
uv run pytest -q
```

**Text chat** (type Saudi Arabic; the tool calls and state changes are printed):
```bash
uv run python -m agent.cli
```
Commands inside: `/state` (full state), `/reset` (new call), `/quit`. Add `--quiet` to hide the tool log.

**Voice** (one audio file per caller turn; a playable Arabic reply per turn). Run the demo with
the synthetic samples in the repo, or with your own recordings:
```bash
uv run python -m voice.cli samples/caller/delivery_to_pickup
uv run python -m voice.cli samples/real
uv run python -m voice.cli my_turn.m4a --stt elevenlabs --tts openai
```
- **Synthetic samples** (`samples/caller/delivery_to_pickup/`): made with OpenAI TTS, so they show
  the pipeline, not real STT accuracy.
- **Your own recordings**: put one clip per caller turn in a folder (e.g. `samples/real/`), named so
  they sort in order (`01.m4a`, `02.m4a`, …); mp3, wav, m4a, ogg, webm, flac and mp4 work.
  `samples/real/` is gitignored, so real voices are never committed. If you record outside opening
  hours, set `MOCK_TIME=13:00` in `.env` so the branches are open.

**Same replies with both TTS voices**, to compare them:
```bash
uv run python -m voice.compare_tts logs/<timestamp>.jsonl
```

**Evaluation set** (real API, costs money, about 10 minutes for `--repeat 3`):
```bash
uv run python -m evals.run                   # 9 scenarios once
uv run python -m evals.run --repeat 3        # each 3 times
uv run python -m evals.run out_of_zone       # only some scenarios
```

## Where outputs go

| What | Where | In git? |
|---|---|---|
| Tool-call log and state per call (text and voice) | `logs/<timestamp>.jsonl` | no |
| Voice replies (mp3) | `out/voice-<timestamp>/` | no |
| TTS comparison | `out/compare-<timestamp>/` | no |
| Mock WhatsApp messages | `logs/whatsapp_outbox.jsonl` | no |
| Eval results (table + transcripts) | `evals/results/<timestamp>.md` and `.json` | yes |
| Eval tool logs | `logs/eval-<timestamp>/` | no |

## Project layout

```
restaurant/   order state, tools, next-step rules, menu and zone data (no LLM)
agent/        the LLM agent: prompt, tool specs, loop, guards, text CLI, log
voice/        STT/TTS providers, pronunciation prep, voice CLI
evals/        scripted real-API scenarios and the runner
tests/        offline tests (no API)
data/         menu CSV (provided) and zones.json (mock, made by us)
design/       working design notes
```
