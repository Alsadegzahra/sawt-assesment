"""Voice turns from audio files: STT -> agent -> TTS, one playable Arabic reply per turn.

    uv run python -m voice.cli samples/caller/delivery_to_pickup     # a folder: one file per turn
    uv run python -m voice.cli my_turn.m4a                           # a single turn
    uv run python -m voice.cli FOLDER --stt elevenlabs --tts openai  # override .env providers
    uv run python -m voice.cli FOLDER --play --step                  # demo: hear both sides, Enter per turn

Files in a folder are taken in name order (01.mp3, 02.mp3, ...). Replies are saved to
out/voice-<timestamp>/ (00-greeting.mp3, 01-reply.mp3, ...). The tool log, the state
after each turn, and STT / agent / TTS times are printed; everything is also in
logs/<timestamp>.jsonl.

--play plays the caller's clip before each turn and the agent's reply after it (macOS
`afplay`), so a viewer hears both sides. --step waits for Enter before each turn.
"""
import argparse
import os
import shutil
import subprocess
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from openai import OpenAI

from agent.cli import GREETING, new_call
from agent.config import load_settings
from agent.display import rtl
from agent.prompt import render_state_block
from restaurant.menu import load_menu
from restaurant.tools import handoff_summary
from restaurant.zones import load_zones
from voice.pipeline import VoiceCall
from voice.providers import PROVIDERS, load_voice_settings, make_stt, make_tts

ROOT = Path(__file__).resolve().parent.parent
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".webm", ".flac", ".mp4"}
GREY, CYAN, RESET = "\033[90m", "\033[36m", "\033[0m"


def audio_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    if path.is_dir():
        files = sorted(p for p in path.iterdir() if p.suffix.lower() in AUDIO_EXTENSIONS)
        if files:
            return files
    raise SystemExit(f"no audio files found at {path}")


def turn_header(number: int, name: str) -> str:
    return f"── Turn {number} ── ({name})"


def play(path: Path, run=subprocess.run) -> None:
    """Play an audio file and wait until it ends (macOS afplay). `run` is swappable for tests."""
    run(["afplay", str(path)], check=False)


def save(audio: bytes | None, path: Path) -> str:
    if audio is None:
        return "(no audio: TTS failed, see log)"
    path.write_bytes(audio)
    return str(path.relative_to(ROOT))


def main() -> None:
    parser = argparse.ArgumentParser(description="Voice turns from audio files")
    parser.add_argument("path", type=Path, help="audio file, or a folder with one file per turn")
    parser.add_argument("--stt", choices=PROVIDERS, help="override STT_PROVIDER")
    parser.add_argument("--tts", choices=PROVIDERS, help="override TTS_PROVIDER")
    parser.add_argument("--play", action="store_true",
                        help="play the caller's clip, then the agent's reply, for each turn (macOS)")
    parser.add_argument("--step", action="store_true", help="wait for Enter before each turn")
    args = parser.parse_args()
    if args.play and not shutil.which("afplay"):
        raise SystemExit("--play needs macOS `afplay`; run without --play and open the mp3 files instead.")

    settings = load_settings()
    voice_settings = load_voice_settings()
    voice_settings = replace(voice_settings, stt_provider=args.stt or voice_settings.stt_provider,
                             tts_provider=args.tts or voice_settings.tts_provider)
    if not os.getenv("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY is missing: copy .env.example to .env and fill it in.")
    files = audio_files(args.path)

    client = OpenAI(timeout=settings.llm_timeout_s, max_retries=settings.llm_max_retries)
    agent = new_call(load_menu(), load_zones(), client, settings, quiet=False)
    call = VoiceCall(agent, make_stt(voice_settings), make_tts(voice_settings))
    out_dir = ROOT / "out" / f"voice-{datetime.now():%Y%m%d-%H%M%S}"
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"STT {call.stt.name} · TTS {call.tts.name} · {len(files)} turn(s) · audio → "
          f"{out_dir.relative_to(ROOT)}")

    greeting = call.say(GREETING)
    print(f"  🔊 {save(greeting.audio, out_dir / '00-greeting.mp3')}")
    if args.play and greeting.audio is not None:
        play(out_dir / "00-greeting.mp3")

    for number, path in enumerate(files, start=1):
        print(f"\n{turn_header(number, path.name)}")
        if args.step:
            input("  ⏎ Enter to play the next caller turn… ")
        if args.play:
            play(path)
        sent_before = len(agent.tools.outbox.messages)
        result = call.handle(path)
        print(rtl(f"المتصل (STT): {result.transcript or '(nothing heard)'}"))
        print(rtl(f"المطعم: {result.reply}"))
        if result.spoken != result.reply:
            print(f"{GREY}  spoken: {rtl(result.spoken)}{RESET}")
        reply_path = out_dir / f"{number:02d}-reply.mp3"
        print(f"  🔊 {save(result.audio, reply_path)}")
        if args.play and result.audio is not None:
            play(reply_path)
        for message in agent.tools.outbox.messages[sent_before:]:
            print(f"{CYAN}  [WhatsApp → {message['to']} · {message['event']}] "
                  f"{rtl(message['text'].replace(chr(10), ' | '))}{RESET}")
        print(GREY + "  " + rtl(render_state_block(agent.tools)).replace("\n", "\n  ") + RESET)
        if agent.tools.state.handoff_requested:
            print(f"\n[Transferred to a human. Summary:]\n{rtl(handoff_summary(agent.tools))}")
            break

    agent.log.end(agent.tools.state)
    print(f"\nDone. Replies in {out_dir.relative_to(ROOT)}; log in {agent.log.path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
