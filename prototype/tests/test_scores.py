import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from lifemaxxing_score import daily_guidance, load_days, score_days
from lifemaxxing_score.cli import main
from lifemaxxing_score.healthexport import Day
from lifemaxxing_score.scores import sleep_score, strain_score, trimp

from .synthetic import build_export, export_file

START = date(2026, 11, 1)
N = 35
LAST = START + timedelta(days=N - 1)


def scores_for(last_day=None):
    days = load_days(export_file(START, N, last_day=last_day))
    return {s.day: s for s in score_days(days)}


class ParseTests(unittest.TestCase):
    def test_sleep_counts_only_asleep_and_maps_to_morning(self):
        days = load_days(export_file(START, 3, last_day={"sleep_h": 6.0}))
        self.assertAlmostEqual(days[START + timedelta(days=2)].sleep_hours, 6.0, places=2)

    def test_overlapping_sleep_sources_are_not_double_counted(self):
        xml = b"""<HealthData>
<Record type="HKCategoryTypeIdentifierSleepAnalysis" startDate="2026-12-01 23:00:00 +0100" endDate="2026-12-02 07:00:00 +0100" value="HKCategoryValueSleepAnalysisAsleepCore"/>
<Record type="HKCategoryTypeIdentifierSleepAnalysis" startDate="2026-12-02 00:00:00 +0100" endDate="2026-12-02 06:30:00 +0100" value="HKCategoryValueSleepAnalysisAsleepUnspecified"/>
</HealthData>"""
        days = load_days(io.BytesIO(xml))
        self.assertAlmostEqual(days[date(2026, 12, 2)].sleep_hours, 8.0)

    def test_since_filters_old_days(self):
        days = load_days(export_file(START, N), since=LAST - timedelta(days=4))
        self.assertEqual(min(days), LAST - timedelta(days=4))


class ScoreTests(unittest.TestCase):
    def test_sleep_score_bounds(self):
        self.assertEqual(sleep_score(8.0), 100)
        self.assertEqual(sleep_score(10.0), 100)
        self.assertEqual(sleep_score(4.0), 50)
        self.assertIsNone(sleep_score(None))

    def test_no_recovery_without_baseline(self):
        s = scores_for()
        self.assertIsNone(s[START].recovery)
        self.assertIsNotNone(s[LAST].recovery)

    def test_normal_day_is_yellow_ish(self):
        rec = scores_for()[LAST].recovery
        self.assertTrue(40 <= rec <= 80, rec)

    def test_bad_night_lowers_recovery(self):
        good = scores_for({"hrv": 75, "rhr": 51, "sleep_h": 8.2})[LAST].recovery
        bad = scores_for({"hrv": 38, "rhr": 63, "sleep_h": 5.0})[LAST].recovery
        self.assertGreaterEqual(good, 67)
        self.assertLess(bad, 34)

    def test_strain_grows_with_load_and_saturates(self):
        rest = scores_for({"workout_min": 0})[LAST].strain
        easy = scores_for({"workout_min": 45, "workout_bpm": 130})[LAST].strain
        hard = scores_for({"workout_min": 90, "workout_bpm": 175})[LAST].strain
        self.assertLess(rest, easy)
        self.assertLess(easy, hard)
        self.assertLessEqual(hard, 21)
        self.assertEqual(strain_score(0), 0)
        self.assertLess(strain_score(10_000), 21.01)

    def test_trimp_ignores_long_gaps(self):
        tz = timezone.utc
        t0 = datetime(2026, 12, 1, 10, tzinfo=tz)
        day = Day(date(2026, 12, 1), hr_samples=[(t0, t0, 160), (t0 + timedelta(hours=5), t0 + timedelta(hours=5), 160)])
        self.assertAlmostEqual(trimp(day, 50, 190), 10 * (110 / 140) * 0.64 * 2.718281828 ** (1.92 * 110 / 140), places=3)


class GuidanceTests(unittest.TestCase):
    def test_red_day_says_recover(self):
        s = scores_for({"hrv": 38, "rhr": 63, "sleep_h": 5.0})
        g = daily_guidance(s[LAST], s[LAST - timedelta(days=1)])
        self.assertEqual(g.zone, "rot")
        self.assertIn("Erholung", g.next_step)

    def test_green_day_says_push(self):
        s = scores_for({"hrv": 75, "rhr": 51, "sleep_h": 8.2})
        g = daily_guidance(s[LAST])
        self.assertEqual(g.zone, "grün")
        self.assertIn("härteste Einheit", g.next_step)

    def test_without_baseline(self):
        s = scores_for()
        g = daily_guidance(s[START])
        self.assertIsNone(g.zone)
        self.assertIn("Baseline", g.next_step)


class CliTests(unittest.TestCase):
    def test_cli_json_from_zip(self):
        import zipfile
        with TemporaryDirectory() as tmp:
            z = Path(tmp) / "export.zip"
            with zipfile.ZipFile(z, "w") as zf:
                zf.writestr("apple_health_export/export.xml", build_export(START, N))
                zf.writestr("apple_health_export/export_cda.xml", "<x/>")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main([str(z), "--days", "5", "--json"])
            self.assertEqual(rc, 0)
            out = json.loads(buf.getvalue())
            self.assertEqual(len(out["days"]), 5)
            self.assertIn("next_step", out["guidance"])

    def test_cli_table(self):
        with TemporaryDirectory() as tmp:
            x = Path(tmp) / "export.xml"
            x.write_bytes(build_export(START, N))
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main([str(x)])
            self.assertEqual(rc, 0)
            self.assertIn("Nächster Schritt", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
