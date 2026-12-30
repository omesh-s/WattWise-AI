
import unittest

import pandas as pd

from src.models.baseline import (
    daily_features,
    fit_baseline
)


class BaselineTests(unittest.TestCase):

    def sample(self):

        rows = []

        for year in [2025, 2026]:

            dates = pd.date_range(
                f"{year}-01-01",
                periods=40
            )

            for i, day in enumerate(dates):

                heat = (i % 3) * 4

                cool = (
                    (i % 5) * 2
                    + (year == 2026)
                )

                energy = (
                    12
                    + heat * 0.2
                    + cool * 0.5
                    + (2 if year == 2026 else 0)
                )

                rows.append({
                    "local_date": day,
                    "energy_kwh": energy,
                    "hours": 24,
                    "heating_degree_hours": heat,
                    "cooling_degree_hours": cool
                })

        return pd.DataFrame(rows)

    def test_known_coefficients(self):

        metrics, predictions = fit_baseline(
            self.sample()
        )

        coefficients = metrics["coefficients"]

        self.assertAlmostEqual(
            coefficients["hours"], 0.5
        )

        self.assertAlmostEqual(
            coefficients["heating_degree_hours"],
            0.2
        )

        self.assertAlmostEqual(
            coefficients["cooling_degree_hours"],
            0.5
        )

        self.assertAlmostEqual(
            metrics["unexplained_change_kwh"],
            80.0
        )

    def test_no_evaluation_target_leakage(self):

        frame = self.sample()

        original, _ = fit_baseline(frame)

        frame.loc[
            frame["local_date"].dt.year.eq(2026),
            "energy_kwh"
        ] += 100

        modified, _ = fit_baseline(frame)

        self.assertEqual(
            original["coefficients"],
            modified["coefficients"]
        )

        self.assertEqual(
            original["evaluation_expected_kwh"],
            modified["evaluation_expected_kwh"]
        )

    def test_insufficient_data(self):

        with self.assertRaises(ValueError):

            fit_baseline(
                self.sample().iloc[:5]
            )

    def test_daylight_saving_features(self):

        timestamps = pd.date_range(
            "2026-03-08T06:00:00Z",
            periods=92,
            freq="15min"
        )

        frame = pd.DataFrame({
            "timestamp_utc": timestamps,
            "energy_kwh": [0.25] * 92,
            "average_power_kw": [1.0] * 92,
            "weather_available": [True] * 92,
            "temperature_c": [10.0] * 92
        })

        result = daily_features(frame)

        self.assertEqual(
            result.iloc[0]["hours"], 23
        )

        self.assertAlmostEqual(
            result.iloc[0]["heating_degree_hours"],
            190.9
        )

        frame.loc[0, "weather_available"] = False
        frame.loc[0, "temperature_c"] = float("nan")

        self.assertTrue(
            daily_features(frame).empty
        )


if __name__ == "__main__":
    unittest.main()
