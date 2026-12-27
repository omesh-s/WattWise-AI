
import csv
import subprocess
import sys
import unittest

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from src.ingestion.coserv import write_csv


class PipelineTests(unittest.TestCase):

    def test_end_to_end_pipeline(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            raw = root / "raw"
            nested = raw / "2026_data"
            nested.mkdir(parents=True)

            source = nested / "energy.csv"
            output = root / "processed" / "energy.csv"

            source.write_text(
                "Usage Information\n"
                "2026-01-01 00:00 to 2026-01-01 00:15,0.150,,\n"
                "2026-01-01 00:15 to 2026-01-01 00:30,0.200,,\n",
                encoding="utf-8"
            )

            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "src.ingestion.coserv",
                    "--input",
                    str(raw),
                    "--output",
                    str(output)
                ],
                capture_output=True,
                text=True
            )

            self.assertEqual(
                result.returncode,
                0,
                msg=result.stderr
            )

            self.assertTrue(output.exists())

            with output.open(
                encoding="utf-8",
                newline=""
            ) as file:
                rows = list(csv.DictReader(file))

            self.assertEqual(len(rows), 2)

            self.assertEqual(
                sum(Decimal(row["energy_kwh"]) for row in rows),
                Decimal("0.350")
            )

            self.assertEqual(
                rows[0]["timestamp_utc"],
                "2026-01-01T06:00:00+00:00"
            )

    def test_failed_write_preserves_existing_data(self):
        with TemporaryDirectory() as directory:
            output = Path(directory) / "energy.csv"
            output.write_text("existing data", encoding="utf-8")

            def failing_readings():
                yield (
                    datetime(2026, 1, 1, tzinfo=timezone.utc),
                    Decimal("0.150")
                )

                raise RuntimeError("Simulated pipeline failure")

            with self.assertRaises(RuntimeError):
                write_csv(failing_readings(), output)

            self.assertEqual(
                output.read_text(encoding="utf-8"),
                "existing data"
            )

            self.assertEqual(
                list(Path(directory).glob("*.tmp")),
                []
            )


if __name__ == "__main__":
    unittest.main()
