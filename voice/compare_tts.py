"""Say the same replies with both TTS providers, to compare voices side by side.

    uv run python -m voice.compare_tts logs/20261212-183747.jsonl

Reads the agent's replies from a voice call's log, prepares them with the current
pronunciation code (so fixes apply to old logs too), adds the greeting, and saves out/compare-<timestamp>/openai/NN.mp3 and elevenlabs/NN.mp3.
Same words for both, so only the voice differs. Voices come from .env
(OPENAI_TTS_VOICE, ELEVENLABS_VOICE_ID).
"""
import argparse
import json
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from agent.cli import GREETING
from voice.pronounce import prepare_for_tts
from voice.providers import PROVIDERS, load_voice_settings, make_tts

ROOT = Path(__file__).resolve().parent.parent


def spoken_texts(log_path: Path) -> list[str]:
    events = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    if not any(e["type"] == "voice" for e in events):
        raise SystemExit(f"no voice turns in {log_path}: use a log from voice.cli")
    texts = [prepare_for_tts(GREETING)]
    for e in events:
        if e["type"] == "agent":  # reply text + the state after that turn (for the IDs)
            state = e["state"]
            ids = (state["order_id"] or "", (state["complaint"] or {}).get("ticket_id", ""))
            texts.append(prepare_for_tts(e["text"], ids))
    return texts


def main() -> None:
    parser = argparse.ArgumentParser(description="Same replies, both TTS providers")
    parser.add_argument("log", type=Path, help="logs/<timestamp>.jsonl from a voice.cli run")
    texts = spoken_texts(parser.parse_args().log)
    settings = load_voice_settings()
    out_dir = ROOT / "out" / f"compare-{datetime.now():%Y%m%d-%H%M%S}"

    for provider in PROVIDERS:
        tts = make_tts(replace(settings, tts_provider=provider))
        folder = out_dir / provider
        folder.mkdir(parents=True, exist_ok=True)
        seconds = []
        for number, text in enumerate(texts):
            start = time.time()
            try:
                (folder / f"{number:02d}.mp3").write_bytes(tts.synthesize(text))
            except Exception as e:
                print(f"{tts.name} {number:02d} FAILED: {type(e).__name__}: {e}")
                continue
            seconds.append(time.time() - start)
        average = sum(seconds) / len(seconds) if seconds else 0
        print(f"{tts.name}: {len(seconds)}/{len(texts)} files, {average:.1f} s each → "
              f"{folder.relative_to(ROOT)}")
    (out_dir / "texts.txt").write_text(
        "\n".join(f"{n:02d}: {t}" for n, t in enumerate(texts)) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
