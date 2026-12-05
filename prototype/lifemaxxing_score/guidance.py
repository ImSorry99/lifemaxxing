"""Regelbasierte Tages-Guidance: ein Score, ein nächster Schritt.

Das ist die Platzhalter-Logik für den späteren KI-Coach. Sie bekommt
dieselben Eingaben, die später ins LLM gehen, und liefert eine Antwort,
gegen die man das LLM vergleichen kann.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .scores import DayScore

GREEN, YELLOW, RED = "grün", "gelb", "rot"


@dataclass
class Guidance:
    zone: str | None
    next_step: str
    reasons: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"zone": self.zone, "next_step": self.next_step, "reasons": self.reasons}


def zone_for(recovery: int | None) -> str | None:
    if recovery is None:
        return None
    if recovery >= 67:
        return GREEN
    if recovery >= 34:
        return YELLOW
    return RED


def daily_guidance(today: DayScore, yesterday: DayScore | None = None) -> Guidance:
    zone = zone_for(today.recovery)
    reasons: list[str] = []

    if today.recovery is not None:
        reasons.append(f"Recovery {today.recovery} ({zone})")
    if today.sleep_hours is not None:
        reasons.append(f"Schlaf {today.sleep_hours:.1f} h")
    if yesterday and yesterday.strain is not None:
        reasons.append(f"Strain gestern {yesterday.strain}")

    short_sleep = today.sleep_hours is not None and today.sleep_hours < 6.5
    hard_yesterday = yesterday is not None and (yesterday.strain or 0) >= 14

    if zone is None:
        step = "Noch keine Baseline: Uhr/Ring heute Nacht tragen. Nach ~4 Nächten gibt's den ersten Recovery-Score."
    elif zone == RED:
        step = "Erholungstag: lockerer Spaziergang statt Training, und heute 30 Minuten früher ins Bett."
    elif zone == YELLOW and hard_yesterday:
        step = "Gestern war hart: heute nur Zone 2 (locker, Nasenatmung), maximal 45 Minuten."
    elif zone == YELLOW:
        step = "Solider Tag: Training normal, aber nicht ans Limit. Fokus auf deine Routinen."
    elif short_sleep:
        step = "Körper ist bereit, Schlaf war knapp: Training ja, aber früh am Tag, und heute Abend den Schlaf nachholen."
    else:
        step = "Heute ist drin: das ist der Tag für deine härteste Einheit der Woche."

    if short_sleep and zone in (YELLOW, GREEN) and "Schlaf" not in step:
        reasons.append("Schlaf unter 6,5 h: heute Abend früher ins Bett")

    return Guidance(zone=zone, next_step=step, reasons=reasons)
