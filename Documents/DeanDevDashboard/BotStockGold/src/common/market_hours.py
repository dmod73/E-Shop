from __future__ import annotations

from datetime import datetime, time
from typing import Tuple

import pytz

ET = pytz.timezone("US/Eastern")


def _now_et() -> datetime:
    return datetime.now(tz=ET)


def _in_timerange(now: datetime, start: time, end: time) -> bool:
    st = now.replace(hour=start.hour, minute=start.minute, second=0, microsecond=0)
    en = now.replace(hour=end.hour, minute=end.minute, second=0, microsecond=0)
    return st <= now <= en


def market_open_now(window: str = "REGULAR") -> bool:
    """
    Devuelve True si estamos en horario hábil.
      REGULAR  → 09:30–16:00 ET
      EXTENDED → 04:00–20:00 ET
    Si está disponible el reloj del broker (adapter Alpaca), se prioriza.
    """
    win = (window or "REGULAR").upper()
    try:
        from src.adapters.alpaca import get_clock  # type: ignore

        clock = get_clock()
        if isinstance(clock, dict) and "is_open" in clock:
            is_open = bool(clock["is_open"])
            if win == "REGULAR":
                return is_open
            if is_open and win == "EXTENDED":
                return True
    except Exception:
        pass

    now = _now_et()
    if now.weekday() >= 5:  # sábado/domingo
        return False

    if win == "EXTENDED":
        return _in_timerange(now, time(4, 0), time(20, 0))

    return _in_timerange(now, time(9, 30), time(16, 0))


def next_windows() -> Tuple[str, str]:
    """Texto simple para UI: ventana activa y hora ET actual."""
    now = _now_et()
    extended_open = market_open_now("EXTENDED")
    label = "EXTENDED 04:00–20:00 ET" if extended_open else "REGULAR 09:30–16:00 ET"
    return label, now.strftime("%Y-%m-%d %H:%M %Z")
