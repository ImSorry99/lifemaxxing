"""CLI: python -m lifemaxxing_score pfad/zu/export.xml [--days 7] [--json]"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from datetime import date, timedelta

from .guidance import daily_guidance
from .healthexport import load_days
from .scores import score_days


def _load(path: str, since: date | None):
    """Nimmt export.xml oder direkt die export.zip vom iPhone."""
    if path.endswith(".zip"):
        with zipfile.ZipFile(path) as zf:
            name = next(n for n in zf.namelist() if n.endswith("/export.xml") or n == "export.xml")
            with zf.open(name) as fh:
                return load_days(fh, since=since)
    return load_days(path, since=since)


def _fmt(v, spec=""):
    return "–" if v is None else format(v, spec)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lifemaxxing_score", description=__doc__)
    p.add_argument("export", help="Apple Health export.xml oder export.zip")
    p.add_argument("--days", type=int, default=7, help="wie viele Tage anzeigen (Default 7)")
    p.add_argument("--age", type=int, help="Alter, für die Maximalpuls-Schätzung")
    p.add_argument("--sleep-need", type=float, default=8.0, help="Schlafbedarf in Stunden")
    p.add_argument("--json", action="store_true", help="JSON statt Tabelle")
    args = p.parse_args(argv)

    # Baseline braucht 30 Tage vor dem ersten angezeigten Tag.
    since = date.today() - timedelta(days=args.days + 40)
    days = _load(args.export, since)
    if not days:  # älterer Export: dann eben alles laden
        days = _load(args.export, None)
    if not days:
        print("Keine passenden Daten im Export gefunden.", file=sys.stderr)
        return 1

    scores = score_days(days, age=args.age, need_hours=args.sleep_need)
    shown = scores[-args.days:]
    prev = scores[-2] if len(scores) > 1 else None
    guide = daily_guidance(scores[-1], prev)

    if args.json:
        print(json.dumps({"days": [s.as_dict() for s in shown], "guidance": guide.as_dict()},
                         ensure_ascii=False, indent=2))
        return 0

    print(f"{'Tag':<11} {'Schlaf h':>8} {'Schlaf':>6} {'HRV':>6} {'RHR':>5} {'Recov':>6} {'Strain':>6}")
    for s in shown:
        print(f"{s.day.isoformat():<11} {_fmt(s.sleep_hours, '.1f'):>8} {_fmt(s.sleep):>6} "
              f"{_fmt(s.hrv, '.0f'):>6} {_fmt(s.rhr, '.0f'):>5} {_fmt(s.recovery):>6} {_fmt(s.strain, '.1f'):>6}")
    print()
    print(f"Nächster Schritt ({guide.zone or 'keine Baseline'}): {guide.next_step}")
    if guide.reasons:
        print("Weil: " + " · ".join(guide.reasons))
    return 0
