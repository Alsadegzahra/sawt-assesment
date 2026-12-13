"""The time used for opening hours (docs/notes/05-pickup.md: hours checked with a mock clock).

Tools take a clock: a function with no arguments that returns the current time.
- real_clock(): the time in Riyadh now (all branches are in Saudi Arabia).
- fixed_clock("23:30"): always the same time, for tests and demos (e.g. a closed branch).
"""
from datetime import datetime, time
from typing import Callable
from zoneinfo import ZoneInfo

Clock = Callable[[], time]

SAUDI_TZ = ZoneInfo("Asia/Riyadh")


def parse_hhmm(text: str) -> time:
    """'06:00' -> time(6, 0). Raises ValueError for anything else."""
    return datetime.strptime(text.strip(), "%H:%M").time()


def real_clock() -> time:
    return datetime.now(SAUDI_TZ).time().replace(second=0, microsecond=0)


def fixed_clock(hhmm: str) -> Clock:
    fixed = parse_hhmm(hhmm)  # checked once, here
    return lambda: fixed
