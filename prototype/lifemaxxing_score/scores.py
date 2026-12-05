"""Schlaf-, Recovery- und Strain-Scores.

Bewusst einfache, offen dokumentierte Formeln, damit man sie gegen das
eigene Gefühl prüfen und nachjustieren kann:

* Schlaf (0-100): geschlafene Stunden relativ zum Schlafbedarf.
* Recovery (1-99): HRV (ln-transformiert) und Ruhepuls gegen die eigene
  30-Tage-Baseline, plus Schlaf. Gleiche Idee wie Whoop/Bevel: nicht der
  absolute Wert zählt, sondern die Abweichung von deinem Normal.
* Strain (0-21): Banister-TRIMP aus den Herzfrequenz-Samples des Tages
  (nur ab 30 % Herzfrequenzreserve), auf eine 0-21-Skala gestaucht, die oben langsam sättigt.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from statistics import mean, pstdev

from .healthexport import Day

BASELINE_DAYS = 30
MIN_BASELINE_POINTS = 4
MAX_SAMPLE_GAP_MIN = 10.0  # längere Lücken zählen nicht als Belastung
STRAIN_SCALE = 150.0  # TRIMP, bei dem ~63 % der Skala erreicht sind
MIN_HRR = 0.3  # darunter ist es Alltag, keine Belastung (sonst sammelt Sitzen Strain)


@dataclass
class DayScore:
    day: date
    sleep_hours: float | None
    sleep: int | None
    hrv: float | None
    rhr: float | None
    recovery: int | None
    strain: float | None
    vo2max: float | None

    def as_dict(self) -> dict:
        d = asdict(self)
        d["day"] = self.day.isoformat()
        return d


def sleep_score(hours: float | None, need_hours: float = 8.0) -> int | None:
    if hours is None:
        return None
    return max(0, min(100, round(hours / need_hours * 100)))


def _baseline(days: dict[date, Day], today: date, getter) -> list[float]:
    vals = []
    for i in range(1, BASELINE_DAYS + 1):
        d = days.get(today - timedelta(days=i))
        if d is not None:
            v = getter(d)
            if v is not None:
                vals.append(v)
    return vals


def recovery_score(days: dict[date, Day], today: date, need_hours: float = 8.0) -> int | None:
    day = days.get(today)
    if day is None or day.hrv is None:
        return None
    hrv_base = _baseline(days, today, lambda d: math.log(d.hrv) if d.hrv else None)
    if len(hrv_base) < MIN_BASELINE_POINTS:
        return None

    hrv_sd = max(pstdev(hrv_base), 0.05)
    hrv_z = (math.log(day.hrv) - mean(hrv_base)) / hrv_sd

    rhr_z = 0.0
    rhr_base = _baseline(days, today, lambda d: d.rhr)
    if day.rhr is not None and len(rhr_base) >= MIN_BASELINE_POINTS:
        rhr_z = (mean(rhr_base) - day.rhr) / max(pstdev(rhr_base), 1.0)

    s = sleep_score(day.sleep_hours, need_hours)
    sleep_z = 0.0 if s is None else (s - 85) / 15

    z = 0.5 * hrv_z + 0.25 * rhr_z + 0.25 * sleep_z
    # z = 0 (ein normaler Tag) landet bei ~60, also im gelben Bereich.
    value = 100 / (1 + math.exp(-(1.2 * z + 0.4)))
    return max(1, min(99, round(value)))


def trimp(day: Day, hr_rest: float, hr_max: float) -> float:
    """Banister-TRIMP über alle HR-Samples des Tages."""
    if hr_max <= hr_rest or not day.hr_samples:
        return 0.0
    samples = sorted(day.hr_samples)
    total = 0.0
    for i, (start, end, bpm) in enumerate(samples):
        if end > start:
            minutes = (end - start).total_seconds() / 60
        elif i + 1 < len(samples):
            minutes = (samples[i + 1][0] - start).total_seconds() / 60
        else:
            minutes = 0.0
        minutes = min(minutes, MAX_SAMPLE_GAP_MIN)
        hrr = (bpm - hr_rest) / (hr_max - hr_rest)
        if hrr < MIN_HRR:
            continue
        hrr = min(hrr, 1.0)
        total += minutes * hrr * 0.64 * math.exp(1.92 * hrr)
    return total


def strain_score(trimp_value: float) -> float:
    return round(21 * (1 - math.exp(-trimp_value / STRAIN_SCALE)), 1)


def estimate_hr_max(days: dict[date, Day], age: int | None = None) -> float | None:
    if age:
        return 208 - 0.7 * age  # Tanaka-Formel
    peaks = [max(b for _, _, b in d.hr_samples) for d in days.values() if d.hr_samples]
    return max(peaks) if peaks else None


def score_days(days: dict[date, Day], age: int | None = None, need_hours: float = 8.0) -> list[DayScore]:
    hr_max = estimate_hr_max(days, age)
    out = []
    for d, day in days.items():
        rest = day.rhr
        if rest is None:
            base = _baseline(days, d, lambda x: x.rhr)
            rest = mean(base) if base else None
        strain = None
        if hr_max and rest and day.hr_samples:
            strain = strain_score(trimp(day, rest, hr_max))
        out.append(
            DayScore(
                day=d,
                sleep_hours=round(day.sleep_hours, 2) if day.sleep_hours else None,
                sleep=sleep_score(day.sleep_hours, need_hours),
                hrv=round(day.hrv, 1) if day.hrv else None,
                rhr=day.rhr,
                recovery=recovery_score(days, d, need_hours),
                strain=strain,
                vo2max=round(mean(day.vo2max), 1) if day.vo2max else None,
            )
        )
    return out
