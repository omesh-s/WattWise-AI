
import argparse
import logging

from pathlib import Path

import numpy as np
import pandas as pd

from src.storage import atomic_write


LOGGER = logging.getLogger(__name__)

LOCAL_TIMEZONE = "America/Chicago"
BASE_TEMPERATURE_C = 18.3

ENERGY_COLUMNS = [
    "timestamp_utc",
    "timestamp_local",
    "energy_kwh",
    "average_power_kw"
]

WEATHER_COLUMNS = [
    "timestamp_utc",
    "temperature_c",
    "relative_humidity_pct",
    "provider",
    "model"
]


def validate_columns(
    frame: pd.DataFrame,
    required: list[str],
    name: str
) -> None:

    missing = set(required) - set(frame.columns)

    if missing:
        raise ValueError(
            f"{name}: Missing columns {sorted(missing)}"
        )

    if frame.empty:
        raise ValueError(f"{name}: Empty dataset")


def normalize_timestamps(
    frame: pd.DataFrame,
    frequency: str,
    name: str
) -> pd.DataFrame:

    frame = frame.copy()

    frame["timestamp_utc"] = pd.to_datetime(
        frame["timestamp_utc"],
        utc=True,
        errors="raise"
    )

    timestamps = frame["timestamp_utc"]

    if timestamps.isna().any():
        raise ValueError(f"{name}: Null timestamps")

    if timestamps.duplicated().any():
        raise ValueError(f"{name}: Duplicate timestamps")

    if not timestamps.is_monotonic_increasing:
        raise ValueError(f"{name}: Unsorted timestamps")

    step = pd.Timedelta(frequency)

    if not timestamps.eq(
        timestamps.dt.floor(frequency)
    ).all():
        raise ValueError(f"{name}: Misaligned timestamps")

    intervals = timestamps.diff().dropna()

    if not intervals.eq(step).all():
        raise ValueError(f"{name}: Missing intervals")

    return frame


def validate_numeric(
    frame: pd.DataFrame,
    columns: list[str],
    name: str
) -> None:

    for column in columns:
        frame[column] = pd.to_numeric(
            frame[column],
            errors="raise"
        )

        values = frame[column].to_numpy(dtype=float)

        if not np.isfinite(values).all():
            raise ValueError(
                f"{name}: Invalid values in {column}"
            )


def prepare_energy(
    energy: pd.DataFrame
) -> pd.DataFrame:

    validate_columns(
        energy, ENERGY_COLUMNS, "Energy"
    )

    energy = normalize_timestamps(
        energy[ENERGY_COLUMNS],
        "15min",
        "Energy"
    )

    validate_numeric(
        energy,
        ["energy_kwh", "average_power_kw"],
        "Energy"
    )

    if (energy["energy_kwh"] < 0).any():
        raise ValueError("Negative energy consumption")

    if not np.allclose(
        energy["average_power_kw"],
        energy["energy_kwh"] * 4,
        rtol=0,
        atol=1e-8
    ):
        raise ValueError("Inconsistent power calculations")

    local_utc = pd.to_datetime(
        energy["timestamp_local"],
        utc=True,
        errors="raise"
    )

    if not local_utc.eq(energy["timestamp_utc"]).all():
        raise ValueError("Inconsistent local timestamps")

    return energy


def prepare_weather(
    weather: pd.DataFrame
) -> pd.DataFrame:

    validate_columns(
        weather, WEATHER_COLUMNS, "Weather"
    )

    weather = normalize_timestamps(
        weather[WEATHER_COLUMNS],
        "1h",
        "Weather"
    )

    validate_numeric(
        weather,
        ["temperature_c", "relative_humidity_pct"],
        "Weather"
    )

    if not weather["relative_humidity_pct"].between(
        0, 100
    ).all():
        raise ValueError("Invalid relative humidity")

    if not weather["provider"].eq("open_meteo").all():
        raise ValueError("Unexpected weather provider")

    if not weather["model"].eq("era5_land").all():
        raise ValueError("Unexpected weather model")

    return weather


def enrich_data(
    energy: pd.DataFrame,
    weather: pd.DataFrame
) -> pd.DataFrame:

    energy = prepare_energy(energy)
    weather = prepare_weather(weather)

    original_count = len(energy)
    original_total = energy["energy_kwh"].sum()

    energy["weather_hour_utc"] = (
        energy["timestamp_utc"].dt.floor("1h")
    )

    weather = weather.rename(columns={
        "timestamp_utc": "weather_hour_utc",
        "provider": "weather_provider",
        "model": "weather_model"
    })

    weather_start = weather["weather_hour_utc"].min()
    weather_end = weather["weather_hour_utc"].max()

    enriched = energy.merge(
        weather,
        on="weather_hour_utc",
        how="left",
        validate="many_to_one",
        indicator=True
    )

    enriched["weather_available"] = (
        enriched["_merge"].eq("both")
    )

    enriched = enriched.drop(columns="_merge")

    within_coverage = enriched[
        "weather_hour_utc"
    ].between(weather_start, weather_end)

    if (
        within_coverage
        & ~enriched["weather_available"]
    ).any():
        raise ValueError("Missing weather within coverage")

    if not enriched["weather_available"].any():
        raise ValueError("No overlapping weather data")

    local_time = enriched[
        "timestamp_utc"
    ].dt.tz_convert(LOCAL_TIMEZONE)

    enriched["local_hour"] = local_time.dt.hour
    enriched["day_of_week"] = local_time.dt.day_of_week
    enriched["month"] = local_time.dt.month

    enriched["is_weekend"] = (
        enriched["day_of_week"] >= 5
    )

    enriched["heating_gap_c"] = (
        BASE_TEMPERATURE_C - enriched["temperature_c"]
    ).clip(lower=0)

    enriched["cooling_gap_c"] = (
        enriched["temperature_c"] - BASE_TEMPERATURE_C
    ).clip(lower=0)

    if len(enriched) != original_count:
        raise ValueError("Energy row count changed")

    if not np.isclose(
        enriched["energy_kwh"].sum(),
        original_total,
        rtol=0,
        atol=1e-6
    ):
        raise ValueError("Energy consumption total changed")

    return enriched


def main() -> None:

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s"
    )

    parser = argparse.ArgumentParser(
        description="Enrich electricity data with weather"
    )

    parser.add_argument(
        "--energy",
        default="data/processed/energy_readings.csv"
    )

    parser.add_argument(
        "--weather",
        default="data/processed/weather_readings.csv"
    )

    parser.add_argument(
        "--output",
        default="data/processed/enriched_readings.csv"
    )

    args = parser.parse_args()

    energy = pd.read_csv(args.energy)
    weather = pd.read_csv(args.weather)

    enriched = enrich_data(energy, weather)

    matched = int(enriched["weather_available"].sum())
    unmatched = len(enriched) - matched

    atomic_write(
        Path(args.output),
        lambda file: enriched.to_csv(file, index=False)
    )

    LOGGER.info("Energy readings: %s", len(enriched))
    LOGGER.info("Weather matched: %s", matched)
    LOGGER.info("Weather unavailable: %s", unmatched)

    LOGGER.info(
        "Weather coverage: %.2f%%",
        matched / len(enriched) * 100
    )

    LOGGER.info(
        "Total energy: %.2f kWh",
        enriched["energy_kwh"].sum()
    )

    LOGGER.info("Saved: %s", args.output)


if __name__ == "__main__":
    main()
