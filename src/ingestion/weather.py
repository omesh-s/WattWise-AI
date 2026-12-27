
import argparse
import csv
import json
import logging
import math
import os

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


API_URL = "https://archive-api.open-meteo.com/v1/archive"
MODEL = "era5_land"
PROVIDER = "open_meteo"
UTC = timezone.utc

LOGGER = logging.getLogger(__name__)

FIELDS = [
    "timestamp_utc",
    "temperature_c",
    "relative_humidity_pct",
    "provider",
    "model"
]


def create_session() -> requests.Session:
    retry = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
        respect_retry_after_header=True
    )

    session = requests.Session()

    session.mount(
        "https://",
        HTTPAdapter(max_retries=retry)
    )

    return session


def fetch_weather(
    latitude: float,
    longitude: float,
    start_date: date,
    end_date: date
) -> dict:

    if start_date > end_date:
        raise ValueError("Start date must precede end date")

    if not -90 <= latitude <= 90:
        raise ValueError("Invalid latitude")

    if not -180 <= longitude <= 180:
        raise ValueError("Invalid longitude")

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "hourly": "temperature_2m,relative_humidity_2m",
        "temperature_unit": "celsius",
        "timezone": "GMT",
        "timeformat": "unixtime",
        "models": MODEL
    }

    LOGGER.info(
        "Fetching weather data from %s to %s",
        start_date,
        end_date
    )

    with create_session() as session:
        response = session.get(
            API_URL,
            params=params,
            timeout=(10, 120)
        )

        response.raise_for_status()

        payload = response.json()

    if not isinstance(payload, dict):
        raise ValueError("Unexpected weather response format")

    if payload.get("error"):
        raise ValueError(
            payload.get("reason", "Weather API error")
        )

    return payload


def parse_weather(
    payload: dict,
    start_date: date,
    end_date: date
) -> list[dict]:

    if start_date > end_date:
        raise ValueError("Invalid date range")

    if payload.get("utc_offset_seconds") != 0:
        raise ValueError("Weather timestamps must use UTC")

    units = payload["hourly_units"]

    if units["temperature_2m"] != "°C":
        raise ValueError("Unexpected temperature unit")

    if units["relative_humidity_2m"] != "%":
        raise ValueError("Unexpected humidity unit")

    hourly = payload["hourly"]

    timestamps = hourly["time"]
    temperatures = hourly["temperature_2m"]
    humidity = hourly["relative_humidity_2m"]

    expected_count = (
        (end_date - start_date).days + 1
    ) * 24

    if not (
        len(timestamps)
        == len(temperatures)
        == len(humidity)
        == expected_count
    ):
        raise ValueError("Incomplete weather data")

    first_timestamp = datetime(
        start_date.year,
        start_date.month,
        start_date.day,
        tzinfo=UTC
    )

    rows = []

    for index, (timestamp, temp, rh) in enumerate(
        zip(timestamps, temperatures, humidity)
    ):
        expected = first_timestamp + timedelta(hours=index)

        if (
            type(timestamp) is not int
            or timestamp != int(expected.timestamp())
        ):
            raise ValueError(
                f"Invalid weather timestamp at row {index}"
            )

        for value in (temp, rh):
            if (
                type(value) not in (int, float)
                or not math.isfinite(value)
            ):
                raise ValueError(
                    f"Invalid weather measurement at row {index}"
                )

        if not 0 <= rh <= 100:
            raise ValueError(
                f"Invalid humidity at row {index}"
            )

        rows.append({
            "timestamp_utc": expected.isoformat(),
            "temperature_c": temp,
            "relative_humidity_pct": rh,
            "provider": PROVIDER,
            "model": MODEL
        })

    LOGGER.info(
        "Validated %s hourly weather readings",
        len(rows)
    )

    return rows


def atomic_write(output: Path, serializer) -> None:
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    temp_path = None

    try:
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=output.parent,
            suffix=".tmp",
            delete=False
        ) as file:

            temp_path = Path(file.name)

            serializer(file)

            file.flush()
            os.fsync(file.fileno())

        os.replace(temp_path, output)

    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def write_weather(rows: list[dict], output: Path) -> None:

    def serialize(file):
        writer = csv.DictWriter(
            file,
            fieldnames=FIELDS
        )
        writer.writeheader()
        writer.writerows(rows)

    atomic_write(output, serialize)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s"
    )

    parser = argparse.ArgumentParser(
        description="Import historical weather data"
    )

    parser.add_argument(
        "--latitude", type=float, required=True
    )

    parser.add_argument(
        "--longitude", type=float, required=True
    )

    parser.add_argument(
        "--start-date",
        type=date.fromisoformat,
        required=True
    )

    parser.add_argument(
        "--end-date",
        type=date.fromisoformat,
        required=True
    )

    parser.add_argument(
        "--output",
        default="data/processed/weather_readings.csv"
    )

    args = parser.parse_args()

    payload = fetch_weather(
        args.latitude,
        args.longitude,
        args.start_date,
        args.end_date
    )

    rows = parse_weather(
        payload,
        args.start_date,
        args.end_date
    )

    raw_output = (
        Path("data/raw/weather")
        / f"weather_{args.start_date}_{args.end_date}.json"
    )

    snapshot = {
        "provider": PROVIDER,
        "model": MODEL,
        "retrieved_at_utc": datetime.now(UTC).isoformat(),
        "requested_latitude": args.latitude,
        "requested_longitude": args.longitude,
        "response": payload
    }

    atomic_write(
        raw_output,
        lambda file: json.dump(snapshot, file, indent=2)
    )

    write_weather(rows, Path(args.output))

    LOGGER.info("Raw response saved to %s", raw_output)
    LOGGER.info("Processed data saved to %s", args.output)


if __name__ == "__main__":
    main()
