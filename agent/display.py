"""Arabic for terminals that don't shape or reorder it (VS Code's terminal shows it reversed
and disconnected). Display only: logs, files and the text sent to TTS are never changed.

On by default in VS Code (TERM_PROGRAM=vscode). Override with ARABIC_DISPLAY=fix or off;
macOS Terminal already handles Arabic, so fixing it there would reverse it twice.
"""
import os

from arabic_reshaper import reshape
from bidi.algorithm import get_display


def fix_enabled() -> bool:
    setting = os.getenv("ARABIC_DISPLAY", "").lower()
    if setting in ("fix", "off"):
        return setting == "fix"
    return os.getenv("TERM_PROGRAM") == "vscode"


def rtl(text: str) -> str:
    """Shape and reorder Arabic line by line for display, if the terminal needs it."""
    if not fix_enabled():
        return text
    return "\n".join(get_display(reshape(line)) for line in str(text).split("\n"))
