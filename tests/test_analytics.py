
import unittest

from datetime import date

import pandas as pd

from src.processing.analytics import (
    build_reports,
    compare_years
)


class AnalyticsTests(unittest.TestCase):

    def sample(self, start, count):

        timestamps = pd.date_range(
            start,
            periods=count,
            freq="15min"
        )

        return pd.DataFrame({
            "timestamp_utc": timestamps,
            "energy_kwh": [0.25] * count,
            "average_power_kw": [1.0] * count,
            "weather_available": [True] * count,
            "temperature_c": [15.0] * count
        })

    def test_normal_day(self):

        summary, reports = build_reports(
            self.sample(
                "2026-01-01T06:00:00Z", 96
            )
        )

        self.assertEqual(
            summary["complete_days"], 1
        )

        self.assertAlmostEqual(
            summary["total_energy_kwh"], 24.0
        )

    def test_daylight_saving_days(self):

        for start, count in [
            ("2026-03-08T06:00:00Z", 92),
            ("2026-11-01T05:00:00Z", 100)
        ]:
            with self.subTest(start=start):

                summary, reports = build_reports(
                    self.sample(start, count)
                )

                self.assertEqual(
                    summary["complete_days"], 1
                )

                self.assertEqual(
                    reports["daily"].iloc[0][
                        "expected_readings"
                    ],
                    count
                )

    def test_partial_day(self):

        summary, reports = build_reports(
            self.sample(
                "2026-01-01T06:00:00Z", 4
            )
        )

        self.assertEqual(
            summary["complete_days"], 0
        )

        self.assertAlmostEqual(
            summary["total_energy_kwh"], 1.0
        )

    def test_missing_weather(self):

        frame = self.sample(
            "2026-01-01T06:00:00Z", 96
        )

        frame.loc[0, "weather_available"] = False
        frame.loc[0, "temperature_c"] = float("nan")

        summary, reports = build_reports(frame)

        self.assertEqual(
            summary["complete_days"], 1
        )

        self.assertEqual(
            summary["complete_weather_days"], 0
        )

    def test_comparable_years(self):

        daily = pd.DataFrame({
            "local_date": [
                date(2025, 1, 1),
                date(2025, 1, 2),
                date(2026, 1, 1)
            ],

            "complete": [True, True, True],

            "energy_kwh": [20.0, 50.0, 25.0]
        })

        result = compare_years(daily)

        self.assertEqual(
            result["days_per_year"], 1
        )

        self.assertAlmostEqual(
            result["change_pct"], 25.0
        )


if __name__ == "__main__":
    unittest.main()
