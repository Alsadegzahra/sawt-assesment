"""Load data/zones.json and find a delivery area from what the caller said.

An area is found by name/alias (after normalisation) or by a national address
short code. There is no fuzzy guessing: if nothing matches, the answer is None
and the agent asks again (docs/notes/04-delivery.md: "never guess").
"""
import json
import re
from dataclasses import dataclass
from datetime import time
from pathlib import Path

from restaurant.clock import parse_hhmm
from restaurant.normalize import match_key, normalize

DEFAULT_ZONES_PATH = Path(__file__).resolve().parent.parent / "data" / "zones.json"

SHORT_CODE_PATTERN = re.compile(r"[A-Z]{4}[0-9]{4}")  # e.g. RNAB2931


@dataclass(frozen=True)
class Branch:
    id: str
    name_ar: str
    name_en: str
    city: str
    address_ar: str
    hours: str  # "06:00-01:00" as written in zones.json (closing after midnight is allowed)
    pickup_prep_min: int
    opens: time  # parsed from hours at load
    closes: time

    def is_open(self, now: time) -> bool:
        if self.opens < self.closes:  # same day, e.g. 09:00-17:00
            return self.opens <= now < self.closes
        return now >= self.opens or now < self.closes  # past midnight, e.g. 06:00-01:00


@dataclass(frozen=True)
class Zone:
    area_id: str
    name_ar: str
    aliases: tuple[str, ...]
    branch: str  # branch id that delivers to this area
    fee_sar: int
    eta_min: int


@dataclass
class ZoneData:
    min_delivery_order_sar: int
    branches: dict[str, Branch]
    zones: dict[str, Zone]  # area_id -> Zone
    short_codes: dict[str, str]  # short code -> area_id
    name_index: dict[str, str]  # area_key(name or alias) -> area_id

    def find_by_name(self, text: str) -> Zone | None:
        """Area name or alias as the caller said it, e.g. "حي الصحافه"."""
        area_id = self.name_index.get(area_key(text))
        return self.zones[area_id] if area_id else None

    def find_by_short_code(self, text: str) -> Zone | None:
        """Short code as STT wrote it, e.g. "rnab 2931" or "RNAB-٢٩٣١"."""
        code = clean_short_code(text)
        if code is None:
            return None
        area_id = self.short_codes.get(code)
        return self.zones[area_id] if area_id else None


def area_key(text: str) -> str:
    """match_key plus dropping a leading "حي" (district): "حي الصحافة" -> "صحافه"."""
    key = match_key(text)
    if key.startswith("حي "):
        key = key[3:]
    return key


def clean_short_code(text: str) -> str | None:
    """Uppercase, drop spaces/dashes, convert Arabic digits; None if not 4 letters + 4 digits.

    Not handled yet: spoken letter names ("آر إن") and number words ("ألفين").
    """
    code = normalize(text).upper().replace(" ", "").replace("_", "")
    return code if SHORT_CODE_PATTERN.fullmatch(code) else None


def load_zones(path: Path = DEFAULT_ZONES_PATH) -> ZoneData:
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)

    branches = {
        branch_id: Branch(id=branch_id, **fields, **_parse_hours(branch_id, fields["hours"]))
        for branch_id, fields in raw["branches"].items()
    }

    zones: dict[str, Zone] = {}
    name_index: dict[str, str] = {}
    for z in raw["zones"]:
        zone = Zone(
            area_id=z["area_id"],
            name_ar=z["name_ar"],
            aliases=tuple(z["aliases"]),
            branch=z["branch"],
            fee_sar=z["fee_sar"],
            eta_min=z["eta_min"],
        )
        if zone.area_id in zones:
            raise ValueError(f"duplicate area_id {zone.area_id}")
        if zone.branch not in branches:
            raise ValueError(f"{zone.area_id}: unknown branch {zone.branch}")
        zones[zone.area_id] = zone

        # Several spellings of one area may share a key; two areas must not.
        for name in (zone.area_id, zone.name_ar, *zone.aliases):
            key = area_key(name)
            if name_index.get(key, zone.area_id) != zone.area_id:
                raise ValueError(f"{name!r} matches both {name_index[key]} and {zone.area_id}")
            name_index[key] = zone.area_id

    short_codes: dict[str, str] = {}
    for code, area_id in raw["short_addresses"].items():
        if code.startswith("_"):  # "_note"
            continue
        if not SHORT_CODE_PATTERN.fullmatch(code):
            raise ValueError(f"short code {code!r} is not 4 letters + 4 digits")
        if area_id not in zones:
            raise ValueError(f"short code {code}: unknown area {area_id}")
        short_codes[code] = area_id

    return ZoneData(
        min_delivery_order_sar=raw["min_delivery_order_sar"],
        branches=branches,
        zones=zones,
        short_codes=short_codes,
        name_index=name_index,
    )


def _parse_hours(branch_id: str, hours: str) -> dict:
    """'06:00-01:00' -> {"opens": time(6, 0), "closes": time(1, 0)}."""
    try:
        opens_text, closes_text = hours.split("-")
        opens, closes = parse_hhmm(opens_text), parse_hhmm(closes_text)
    except ValueError:
        raise ValueError(f"{branch_id}: hours {hours!r} must look like '06:00-01:00'") from None
    if opens == closes:
        raise ValueError(f"{branch_id}: hours {hours!r} open and close at the same time")
    return {"opens": opens, "closes": closes}
