
import unittest
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from src.ingestion.coserv import (
    load_directory,
    read_coserv,
    write_csv
)


class CoServTests(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)

    def make_file(self, name, rows):
        path = self.folder / name

        path.write_text(
            "Usage Information\n" + "\n".join(rows),
            encoding="utf-8"
        )

        return path

    def test_parse_and_export(self):
        path = self.make_file("data.csv", [
            "2026-01-01 00:00 to 2026-01-01 00:15,0.150,,",
            "2026-01-01 00:15 to 2026-01-01 00:30,0.200,,"
        ])

        rows = read_coserv(path)

        self.assertEqual(len(rows), 2)

        self.assertEqual(
            rows[0][0].isoformat(),
            "2026-01-01T06:00:00+00:00"
        )

        self.assertEqual(
            sum(kwh for _, kwh in rows),
            Decimal("0.350")
        )

        output = self.folder / "processed.csv"
        write_csv(rows, output)

        self.assertIn("0.600", output.read_text())

    def test_duplicates(self):
        row = "2026-01-01 00:00 to 2026-01-01 00:15,0.150,,"

        self.make_file("a.csv", [row])
        self.make_file("b.csv", [row])

        self.assertEqual(
            len(load_directory(self.folder)), 1
        )

    def test_gap(self):
        path = self.make_file("data.csv", [
            "2026-01-01 00:00 to 2026-01-01 00:15,0.150,,",
            "2026-01-01 00:30 to 2026-01-01 00:45,0.200,,"
        ])

        with self.assertRaisesRegex(
            ValueError, "Invalid 15-minute sequence"
        ):
            read_coserv(path)

    def test_spring_forward(self):
        rows = []

        for hour, next_hour in [(0, 1), (1, 3)]:
            for minute in (0, 15, 30, 45):
                start = f"{hour:02}:{minute:02}"

                end = (
                    f"{next_hour:02}:00"
                    if minute == 45
                    else f"{hour:02}:{minute + 15:02}"
                )

                rows.append(
                    f"2026-03-08 {start} to "
                    f"2026-03-08 {end},0.100,,"
                )

        readings = read_coserv(
            self.make_file("data.csv", rows)
        )

        self.assertEqual(len(readings), 8)

        self.assertEqual(
            readings[-1][0] - readings[0][0],
            timedelta(minutes=105)
        )

    def test_fall_back(self):
        rows = []

        for hour, next_hour in [
            (0, 1), (1, 2), (2, 2), (2, 3)
        ]:
            for minute in (0, 15, 30, 45):
                start = f"{hour:02}:{minute:02}"

                end = (
                    f"{next_hour:02}:00"
                    if minute == 45
                    else f"{hour:02}:{minute + 15:02}"
                )

                rows.append(
                    f"2026-11-01 {start} to "
                    f"2026-11-01 {end},0.100,,"
                )

        readings = read_coserv(
            self.make_file("data.csv", rows)
        )

        self.assertEqual(len(readings), 16)

        self.assertEqual(
            readings[-1][0] - readings[0][0],
            timedelta(minutes=225)
        )
