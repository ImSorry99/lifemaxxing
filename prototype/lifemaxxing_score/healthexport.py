"""Apple-Health-Export (export.xml) einlesen und pro Tag verdichten.

Nur stdlib. Die Datei wird per iterparse gestreamt, weil echte Exporte
schnell mehrere hundert MB groß sind.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean
from typing import Iterable

HRV = "HKQuantityTypeIdentifierHeartRateVariabilitySDNN"
RESTING_HR = "HKQuantityTypeIdentifierRestingHeartRate"
HEART_RATE = "HKQuantityTypeIdentifierHeartRate"
VO2MAX = "HKQuantityTypeIdentifierVO2Max"
SLEEP = "HKCategoryTypeIdentifierSleepAnalysis"

# Alle "asleep"-Werte zählen als Schlaf; InBed und Awake nicht.
ASLEEP_VALUES = {
    "HKCategoryValueSleepAnalysisAsleep",
    "HKCategoryValueSleepAnalysisAsleepUnspecified",
    "HKCategoryValueSleepAnalysisAsleepCore",
    "HKCategoryValueSleepAnalysisAsleepDeep",
    "HKCategoryValueSleepAnalysisAsleepREM",
}

WANTED = {HRV, RESTING_HR, HEART_RATE, VO2MAX, SLEEP}


def parse_ts(value: str) -> datetime:
    """Apple-Format: '2026-12-01 23:14:05 +0100'."""
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S %z")


@dataclass
class Day:
    day: date
    hrv_ms: list[float] = field(default_factory=list)
    resting_hr: list[float] = field(default_factory=list)
    vo2max: list[float] = field(default_factory=list)
    sleep_min: float = 0.0
    # (start, end, bpm) Herzfrequenz-Samples für Strain
    hr_samples: list[tuple[datetime, datetime, float]] = field(default_factory=list)

    @property
    def hrv(self) -> float | None:
        return mean(self.hrv_ms) if self.hrv_ms else None

    @property
    def rhr(self) -> float | None:
        return min(self.resting_hr) if self.resting_hr else None

    @property
    def sleep_hours(self) -> float | None:
        return self.sleep_min / 60 if self.sleep_min else None


def iter_records(source) -> Iterable[dict]:
    """Liefert die Attribute aller relevanten <Record>-Elemente."""
    for _event, elem in ET.iterparse(source, events=("end",)):
        if elem.tag == "Record" and elem.get("type") in WANTED:
            yield dict(elem.attrib)
        if elem.tag in ("Record", "Workout", "ActivitySummary"):
            elem.clear()


def load_days(source, since: date | None = None) -> dict[date, Day]:
    """Liest export.xml (Pfad oder Datei-Objekt) und gruppiert nach Tag."""
    if isinstance(source, (str, Path)):
        source = str(source)
    days: dict[date, Day] = defaultdict(lambda: Day(date.min))
    sleep_intervals: list[tuple[datetime, datetime]] = []

    for rec in iter_records(source):
        start = parse_ts(rec["startDate"])
        end = parse_ts(rec["endDate"])
        kind = rec["type"]
        if kind == SLEEP:
            if rec.get("value") in ASLEEP_VALUES:
                sleep_intervals.append((start, end))
            continue
        try:
            val = float(rec["value"])
        except (KeyError, ValueError):
            continue
        d = start.date()
        if since and d < since:
            continue
        day = days[d]
        day.day = d
        if kind == HRV:
            day.hrv_ms.append(val)
        elif kind == RESTING_HR:
            day.resting_hr.append(val)
        elif kind == VO2MAX:
            day.vo2max.append(val)
        elif kind == HEART_RATE:
            day.hr_samples.append((start, end, val))

    for d, minutes in _sleep_minutes_by_morning(sleep_intervals).items():
        if since and d < since:
            continue
        day = days[d]
        day.day = d
        day.sleep_min = minutes

    return dict(sorted(days.items()))


def _sleep_minutes_by_morning(intervals: list[tuple[datetime, datetime]]) -> dict[date, float]:
    """Summiert Schlaf pro Morgen. Überlappende Quellen (Watch + Ring)
    werden zusammengeführt, damit nichts doppelt zählt."""
    if not intervals:
        return {}
    intervals.sort()
    merged: list[list[datetime]] = []
    for s, e in intervals:
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    out: dict[date, float] = defaultdict(float)
    for s, e in merged:
        # Schlaf, der bis 12 Uhr endet, gehört zum Morgen dieses Tages.
        # Später endender Schlaf (Nickerchen) zählt für den nächsten Morgen.
        key = e.date() if e.hour < 12 else (e + timedelta(days=1)).date()
        out[key] += (e - s).total_seconds() / 60
    return dict(out)
