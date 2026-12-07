import re
from decimal import Decimal
from typing import Optional, Union

Counter = Union[int, Decimal]
_DURATION_PART = re.compile(r"(\d+)([wdhms])")
_UNIT_SECONDS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_routeros_uptime(value: Optional[str]) -> Optional[int]:
    if value is None or not value:
        return None

    normalized = value.lower()
    if not normalized[0].isdigit():
        return None

    parts = list(_DURATION_PART.finditer(normalized))
    if not parts or "".join(part.group(0) for part in parts) != normalized:
        raise ValueError("format de durée RouterOS non reconnu")

    units = [part.group(2) for part in parts]
    if len(set(units)) != len(units):
        raise ValueError("unité de durée répétée")

    return sum(int(part.group(1)) * _UNIT_SECONDS[part.group(2)] for part in parts)


def counter_delta(previous: Optional[Counter], current: Optional[Counter]) -> Counter:
    if previous is None or current is None:
        return 0
    if current >= previous:
        return current - previous
    return current
