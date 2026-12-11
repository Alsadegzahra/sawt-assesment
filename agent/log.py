"""Tool-call log: printed in the terminal (for the demo) and saved as JSON lines (as evidence).

One file per call: logs/<timestamp>.jsonl. Each line is one event: user text, tool
call (with the full result), agent reply (with the state after the turn), error,
guard (code corrected the model), end.
"""
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from restaurant.state import OrderState

GREY, GREEN, RED, YELLOW, RESET = "\033[90m", "\033[32m", "\033[31m", "\033[33m", "\033[0m"


class CallLog:
    def __init__(self, path: Path | None = None, quiet: bool = False):
        self.path = path
        self.quiet = quiet
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)

    def user(self, text: str) -> None:
        self._save({"type": "user", "text": text})

    def tool(self, name: str, args: dict, result: dict) -> None:
        self._save({"type": "tool", "name": name, "args": args, "result": result})
        if self.quiet:
            return
        args_text = ", ".join(f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in args.items())
        print(f"{GREY}  → {name}({args_text}){RESET}")
        if result.get("ok"):
            version = result.get("summary", {}).get("version", "?")
            print(f"{GREEN}  ✓ v{version} · next: {result.get('next_needed')}{RESET}")
        else:
            print(f"{RED}  ✗ {result.get('error')}{RESET}")

    def agent(self, text: str, state: OrderState) -> None:
        self._save({"type": "agent", "text": text, "state": asdict(state)})

    def error(self, message: str) -> None:
        self._save({"type": "error", "message": message})
        if not self.quiet:
            print(f"{RED}  ! {message}{RESET}")

    def guard(self, message: str, draft: str = "") -> None:
        """Code corrected something the model did (e.g. claimed a transfer without the tool).
        `draft` is the model's reply that the guard rejected or acted on (kept as evidence)."""
        self._save({"type": "guard", "message": message, "draft": draft})
        if not self.quiet:
            print(f"{YELLOW}  ⚑ guard: {message}{RESET}")
            if draft:
                print(f"{YELLOW}    draft: {draft}{RESET}")

    def end(self, state: OrderState) -> None:
        self._save({"type": "end", "state": asdict(state)})

    def _save(self, event: dict) -> None:
        if self.path is None:
            return
        event = {"time": datetime.now().isoformat(timespec="seconds"), **event}
        # Append and close every time, so the evidence survives a crash.
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
