
import unittest

from datetime import date, datetime, timezone

from src.ingestion.weather import parse_weather


class WeatherTests(unittest.TestCase):

    def setUp(self):
        self.day = date(2026, 1, 1)

        start = int(
            datetime(
                2026, 1, 1, tzinfo=timezone.utc
            ).timestamp()
        )

        self.payload = {
            "utc_offset_seconds": 0,

            "hourly_units": {
                "temperature_2m": "°C",
                "relative_humidity_2m": "%"
            },

            "hourly": {
                "time": [
                    start + i * 3600 for i in range(24)
                ],
                "temperature_2m": [10.0] * 24,
                "relative_humidity_2m": [65] * 24
            }
        }

    def test_valid_weather(self):
        rows = parse_weather(
            self.payload, self.day, self.day
        )

        self.assertEqual(len(rows), 24)

        self.assertEqual(
            rows[0]["temperature_c"], 10.0
        )

        self.assertEqual(
            rows[0]["timestamp_utc"],
            "2026-01-01T00:00:00+00:00"
        )

    def test_missing_reading(self):
        self.payload["hourly"]["temperature_2m"].pop()

        with self.assertRaises(ValueError):
            parse_weather(
                self.payload, self.day, self.day
            )

    def test_invalid_humidity(self):
        self.payload["hourly"]["relative_humidity_2m"][0] = 150

        with self.assertRaises(ValueError):
            parse_weather(
                self.payload, self.day, self.day
            )

    def test_null_temperature(self):
        self.payload["hourly"]["temperature_2m"][0] = None

        with self.assertRaises(ValueError):
            parse_weather(
                self.payload, self.day, self.day
            )

    def test_duplicate_timestamp(self):
        times = self.payload["hourly"]["time"]
        times[1] = times[0]

        with self.assertRaises(ValueError):
            parse_weather(
                self.payload, self.day, self.day
            )

    def test_invalid_timezone(self):
        self.payload["utc_offset_seconds"] = -21600

        with self.assertRaises(ValueError):
            parse_weather(
                self.payload, self.day, self.day
            )


if __name__ == "__main__":
    unittest.main()
