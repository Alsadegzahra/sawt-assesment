"""Chat with the Hybrid agent in the terminal (text only).

    uv run python -m agent.cli            # with the tool-call log
    uv run python -m agent.cli --quiet    # replies only

Commands: /state (full state as JSON), /reset (new call), /quit
Mock WhatsApp messages are printed and appended to logs/whatsapp_outbox.jsonl.
When the agent hands off to a human, the summary is printed and a new call starts.
"""
import argparse
import json
import os
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from openai import OpenAI

from agent.config import Settings, load_settings
from agent.display import rtl
from agent.hybrid import HybridAgent
from agent.log import CallLog
from restaurant.clock import fixed_clock, real_clock
from restaurant.menu import load_menu
from restaurant.outbox import Outbox
from restaurant.tools import Tools, handoff_summary
from restaurant.zones import load_zones

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
GREETING = "هلا والله، حياك الله! وش تحب تطلب اليوم؟"
OUTBOX_PATH = LOG_DIR / "whatsapp_outbox.jsonl"


def new_call(menu, zd, client, settings: Settings, quiet: bool) -> HybridAgent:
    path = LOG_DIR / f"{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    clock = fixed_clock(settings.mock_time) if settings.mock_time else real_clock
    tools = Tools(menu, zd, clock=clock, outbox=Outbox(OUTBOX_PATH))
    tools.state.caller_phone = settings.caller_phone
    agent = HybridAgent(tools, client, settings.llm_model, CallLog(path, quiet),
                        settings.llm_reasoning_effort)
    time_text = f"{settings.mock_time} (MOCK_TIME)" if settings.mock_time else "Riyadh now"
    print(f"\n--- new call · model {settings.llm_model} (reasoning {settings.llm_reasoning_effort})"
          f" · clock {time_text} · log {path.relative_to(LOG_DIR.parent)} ---")
    print(rtl(f"المطعم: {GREETING}"))
    return agent


def main() -> None:
    parser = argparse.ArgumentParser(description="Text chat with the restaurant agent")
    parser.add_argument("--quiet", action="store_true", help="hide the tool-call log")
    quiet = parser.parse_args().quiet

    settings = load_settings()
    if not os.getenv("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY is missing: copy .env.example to .env and fill it in.")
    client = OpenAI(timeout=settings.llm_timeout_s, max_retries=settings.llm_max_retries)
    menu, zd = load_menu(), load_zones()

    agent = new_call(menu, zd, client, settings, quiet)
    while True:
        try:
            text = input("أنت: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        if text == "/quit":
            break
        if text == "/state":
            print(json.dumps(asdict(agent.tools.state), ensure_ascii=False, indent=2))
            continue
        if text == "/reset":
            agent.log.end(agent.tools.state)
            agent = new_call(menu, zd, client, settings, quiet)
            continue
        sent_before = len(agent.tools.outbox.messages)
        print(rtl(f"المطعم: {agent.turn(text)}"))
        for message in agent.tools.outbox.messages[sent_before:]:
            print(f"\n[WhatsApp → {message['to']} · {message['event']}]\n{rtl(message['text'])}\n")
        if agent.tools.state.handoff_requested:
            print(f"\n[Transferred to a human. Summary:]\n{rtl(handoff_summary(agent.tools))}")
            agent.log.end(agent.tools.state)
            agent = new_call(menu, zd, client, settings, quiet)

    agent.log.end(agent.tools.state)


if __name__ == "__main__":
    main()
