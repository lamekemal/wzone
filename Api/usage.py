import re
from decimal import Decimal
from typing import Optional, Union

Counter = Union[int, Decimal]
_DURATION_PART = re.compile(r"(\d+)([wdhms])")
_CLOCK_DURATION = re.compile(r"(?:(\d+)w)?\s*(?:(\d+)d)?\s*(\d+):(\d{2}):(\d{2})")
_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_routeros_uptime(value: Optional[str]) -> Optional[int]:
    if value is None or not value:
        return None

    normalized = value.strip().lower()
    if not normalized:
        return None
    if not normalized[0].isdigit():
        return None

    clock = _CLOCK_DURATION.fullmatch(normalized)
    if clock:
        weeks, days, hours, minutes, seconds = (int(part or 0) for part in clock.groups())
        if minutes > 59 or seconds > 59:
            raise ValueError(f"format de durée RouterOS non reconnu: {value!r}")
        return weeks * _UNIT_SECONDS["w"] + days * _UNIT_SECONDS["d"] + hours * 3600 + minutes * 60 + seconds

    parts = list(_DURATION_PART.finditer(normalized))
    if not parts or "".join(part.group(0) for part in parts) != normalized:
        raise ValueError(f"format de durée RouterOS non reconnu: {value!r}")

    units = [part.group(2) for part in parts]
    if len(set(units)) != len(units):
        raise ValueError(f"unité de durée répétée dans {value!r}")

    return sum(int(part.group(1)) * _UNIT_SECONDS[part.group(2)] for part in parts)


def counter_delta(previous: Optional[Counter], current: Optional[Counter]) -> Counter:
    if previous is None or current is None:
        return 0
    if current >= previous:
        return current - previous
    return current
