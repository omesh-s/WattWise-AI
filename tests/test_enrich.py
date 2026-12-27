
import unittest

import pandas as pd

from src.processing.enrich import enrich_data


class EnrichmentTests(unittest.TestCase):

    def setUp(self):

        timestamps = pd.date_range(
            "2026-01-01T06:00:00Z",
            periods=8,
            freq="15min"
        )

        self.energy = pd.DataFrame({
            "timestamp_utc": timestamps,
            "timestamp_local": timestamps.tz_convert(
                "America/Chicago"
            ),
            "energy_kwh": [0.25] * 8,
            "average_power_kw": [1.0] * 8
        })

        self.weather = pd.DataFrame({
            "timestamp_utc": pd.date_range(
                "2026-01-01T06:00:00Z",
                periods=2,
                freq="1h"
            ),
            "temperature_c": [10.0, 30.0],
            "relative_humidity_pct": [60, 50],
            "provider": ["open_meteo"] * 2,
            "model": ["era5_land"] * 2
        })

    def test_join_preserves_energy(self):

        result = enrich_data(
            self.energy, self.weather
        )

        self.assertEqual(len(result), 8)

        self.assertAlmostEqual(
            result["energy_kwh"].sum(),
            2.0
        )

        self.assertTrue(
            result["weather_available"].all()
        )

    def test_feature_engineering(self):

        result = enrich_data(
            self.energy, self.weather
        )

        self.assertAlmostEqual(
            result.iloc[0]["heating_gap_c"],
            8.3
        )

        self.assertAlmostEqual(
            result.iloc[4]["cooling_gap_c"],
            11.7
        )

        self.assertEqual(
            result.iloc[0]["local_hour"],
            0
        )

    def test_missing_weather_preserves_records(self):

        result = enrich_data(
            self.energy,
            self.weather.iloc[:1]
        )

        self.assertEqual(len(result), 8)

        self.assertEqual(
            result["weather_available"].sum(),
            4
        )

        self.assertTrue(
            pd.isna(result.iloc[4]["temperature_c"])
        )

    def test_duplicate_weather_rejected(self):

        duplicate = pd.concat([
            self.weather,
            self.weather.iloc[:1]
        ])

        with self.assertRaises(ValueError):
            enrich_data(self.energy, duplicate)


if __name__ == "__main__":
    unittest.main()
