"""Erzeugt einen kleinen, künstlichen Apple-Health-Export für Tests und Demos."""
from __future__ import annotations

import io
import random
from datetime import date, datetime, timedelta

TZ = "+0100"


def _ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S ") + TZ


def _rec(kind: str, start: datetime, end: datetime, value) -> str:
    return (f'<Record type="{kind}" sourceName="Apple Watch" unit="x" '
            f'startDate="{_ts(start)}" endDate="{_ts(end)}" value="{value}"/>')


def build_export(start: date, n_days: int, seed: int = 1, last_day: dict | None = None) -> bytes:
    """n_days Tage mit stabiler Baseline. last_day überschreibt Werte des
    letzten Tages: hrv, rhr, sleep_h, workout_min, workout_bpm."""
    rnd = random.Random(seed)
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<HealthData>"]
    for i in range(n_days):
        d = start + timedelta(days=i)
        is_last = i == n_days - 1
        o = last_day if (is_last and last_day) else {}
        hrv = o.get("hrv", 60 + rnd.uniform(-5, 5))
        rhr = o.get("rhr", 55 + rnd.uniform(-1.5, 1.5))
        sleep_h = o.get("sleep_h", 7.5 + rnd.uniform(-0.4, 0.4))
        morning = datetime(d.year, d.month, d.day, 7, 0)
        bed = morning - timedelta(hours=sleep_h)
        # Schlaf in zwei Phasen, plus "InBed" (darf nicht zählen)
        mid = bed + (morning - bed) / 2
        lines.append(_rec("HKCategoryTypeIdentifierSleepAnalysis", bed - timedelta(minutes=20), morning,
                          "HKCategoryValueSleepAnalysisInBed"))
        lines.append(_rec("HKCategoryTypeIdentifierSleepAnalysis", bed, mid,
                          "HKCategoryValueSleepAnalysisAsleepCore"))
        lines.append(_rec("HKCategoryTypeIdentifierSleepAnalysis", mid, morning,
                          "HKCategoryValueSleepAnalysisAsleepDeep"))
        lines.append(_rec("HKQuantityTypeIdentifierHeartRateVariabilitySDNN", morning, morning, round(hrv, 1)))
        lines.append(_rec("HKQuantityTypeIdentifierRestingHeartRate", morning, morning, round(rhr, 1)))
        # Tagespuls: alle 10 Min Ruhewerte von 8 bis 22 Uhr
        t = datetime(d.year, d.month, d.day, 8, 0)
        while t.hour < 22:
            lines.append(_rec("HKQuantityTypeIdentifierHeartRate", t, t, 70))
            t += timedelta(minutes=10)
        # Workout: jede Minute ein Sample
        wmin = o.get("workout_min", 45 if i % 2 == 0 else 0)
        wbpm = o.get("workout_bpm", 150)
        w = datetime(d.year, d.month, d.day, 18, 0)
        for m in range(wmin):
            tt = w + timedelta(minutes=m)
            lines.append(_rec("HKQuantityTypeIdentifierHeartRate", tt, tt, wbpm))
        if i % 7 == 0:
            lines.append(_rec("HKQuantityTypeIdentifierVO2Max", morning, morning, 48.2))
    lines.append("</HealthData>")
    return "\n".join(lines).encode()


def export_file(*args, **kwargs) -> io.BytesIO:
    return io.BytesIO(build_export(*args, **kwargs))
