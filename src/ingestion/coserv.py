
import argparse
import csv
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo
import os
from tempfile import NamedTemporaryFile

LOCAL = ZoneInfo("America/Chicago")
UTC = timezone.utc
STEP = timedelta(minutes=15)

PERIOD = re.compile(
    r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}) to "
    r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2})"
)


def matches_local(value, instant):
    local = instant.astimezone(LOCAL)
    wall = local.replace(tzinfo=None)

    # CoServ labels the repeated fall-back hour as 02:xx.
    return value == wall or (
        local.fold == 1
        and value == wall + timedelta(hours=1)
    )


def read_coserv(path):
    path = Path(path)
    readings = []
    instant = None

    with path.open(encoding="utf-8-sig", newline="") as file:
        for line, row in enumerate(csv.reader(file), 1):
            if not row:
                continue

            match = PERIOD.fullmatch(row[0].strip())

            if not match:
                if re.match(r"\s*\d{4}-\d{2}-\d{2}", row[0]):
                    raise ValueError(
                        f"{path.name}:{line}: Invalid timestamp"
                    )
                continue

            start, end = map(
                datetime.fromisoformat, match.groups()
            )

            if instant is None:
                if start.time() != datetime.min.time():
                    raise ValueError(
                        f"{path.name}: Expected a midnight start"
                    )

                instant = start.replace(
                    tzinfo=LOCAL
                ).astimezone(UTC)

            next_instant = instant + STEP

            if (
                not matches_local(start, instant)
                or not matches_local(end, next_instant)
            ):
                raise ValueError(
                    f"{path.name}:{line}: "
                    "Invalid 15-minute sequence"
                )

            kwh = Decimal(row[1].strip())

            if not kwh.is_finite() or kwh < 0:
                raise ValueError(
                    f"{path.name}:{line}: Invalid usage"
                )

            readings.append((instant, kwh))
            instant = next_instant

    if not readings:
        raise ValueError(f"{path.name}: No readings found")

    return readings


def load_directory(directory):
    merged = {}
    files = sorted(Path(directory).rglob("*.csv"))

    if not files:
        raise ValueError("No CSV files found")

    for path in files:
        for timestamp, kwh in read_coserv(path):
            if timestamp in merged and merged[timestamp] != kwh:
                raise ValueError(
                    f"Conflicting reading at {timestamp}"
                )

            merged[timestamp] = kwh

    readings = sorted(merged.items())

    for (previous, _), (current, _) in zip(
        readings, readings[1:]
    ):
        if current - previous != STEP:
            raise ValueError(
                f"Missing interval after {previous}"
            )

    return readings



def write_csv(readings, output):
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    temp_path = None

    try:
        with NamedTemporaryFile(
            mode="w",
            newline="",
            encoding="utf-8",
            dir=output.parent,
            prefix=f".{output.name}.",
            suffix=".tmp",
            delete=False
        ) as file:
            temp_path = Path(file.name)
            writer = csv.writer(file)

            writer.writerow([
                "timestamp_utc",
                "timestamp_local",
                "energy_kwh",
                "average_power_kw"
            ])

            for timestamp, kwh in readings:
                writer.writerow([
                    timestamp.isoformat(),
                    timestamp.astimezone(LOCAL).isoformat(),
                    kwh,
                    kwh * 4
                ])

            file.flush()
            os.fsync(file.fileno())

        os.replace(temp_path, output)

    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(
        description="Import CoServ energy data"
    )

    parser.add_argument(
        "--input", default="data/raw"
    )

    parser.add_argument(
        "--output",
        default="data/processed/energy_readings.csv"
    )

    args = parser.parse_args()

    readings = load_directory(args.input)
    write_csv(readings, args.output)

    print(f"Readings: {len(readings):,}")
    print(
        f"Total energy: "
        f"{sum(kwh for _, kwh in readings):,.2f} kWh"
    )
    print(f"Saved: {args.output}")


if __name__ == "__main__":
    main()
