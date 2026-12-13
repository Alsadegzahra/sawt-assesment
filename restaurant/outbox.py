"""Mock WhatsApp (docs/notes/08-whatsapp-mock.md).

A real integration needs the WhatsApp Business API, which is out of scope. The
outbox keeps every "sent" message in memory and, with a path, appends it to a
JSON-lines file that the demo can show.
"""
import json
from datetime import datetime
from pathlib import Path


class Outbox:
    def __init__(self, path: Path | None = None):
        self.path = path
        self.messages: list[dict] = []

    def send(self, to: str, event: str, text: str) -> None:
        """Raises OSError if the file can't be written (the tool reports it as a failure)."""
        message = {"time": datetime.now().isoformat(timespec="seconds"),
                   "to": to, "event": event, "text": text}
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(message, ensure_ascii=False) + "\n")
        self.messages.append(message)
