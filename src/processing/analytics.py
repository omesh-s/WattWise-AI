
import argparse
import json

from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from src.storage import atomic_write


LOCAL = ZoneInfo("America/Chicago")
UTC = timezone.utc


def expected_intervals(day):
    start = datetime.combine(
        day, time.min, LOCAL
    ).astimezone(UTC)

    end = datetime.combine(
        day + timedelta(days=1),
        time.min,
        LOCAL
    ).astimezone(UTC)

    return int(
        (end - start).total_seconds() // 900
    )


def prepare(frame: pd.DataFrame) -> pd.DataFrame:

    frame = frame.copy()

    if frame.empty:
        raise ValueError("Empty dataset")

    timestamps = pd.to_datetime(
        frame["timestamp_utc"],
        utc=True,
        errors="raise"
    )

    if (
        timestamps.isna().any()
        or not timestamps.eq(
            timestamps.dt.floor("15min")
        ).all()
        or not timestamps.diff().dropna().eq(
            pd.Timedelta("15min")
        ).all()
    ):
        raise ValueError("Invalid timestamp sequence")

    for name in [
        "energy_kwh",
        "average_power_kw",
        "temperature_c"
    ]:
        frame[name] = pd.to_numeric(
            frame[name],
            errors="raise"
        )

    energy = frame["energy_kwh"].to_numpy(dtype=float)

    power = frame[
        "average_power_kw"
    ].to_numpy(dtype=float)

    if (
        not np.isfinite(energy).all()
        or (energy < 0).any()
        or not np.allclose(
            power,
            energy * 4,
            rtol=0,
            atol=1e-8
        )
    ):
        raise ValueError("Invalid electricity values")

    available = (
        frame["weather_available"]
        .astype(str)
        .str.lower()
        .map({"true": True, "false": False})
    )

    if available.isna().any():
        raise ValueError(
            "Invalid weather availability flag"
        )

    if (
        not available.eq(
            frame["temperature_c"].notna()
        ).all()
        or not np.isfinite(
            frame.loc[
                available, "temperature_c"
            ].to_numpy(dtype=float)
        ).all()
    ):
        raise ValueError("Inconsistent weather data")

    local = timestamps.dt.tz_convert(LOCAL)

    frame["timestamp_utc"] = timestamps
    frame["local_date"] = local.dt.date
    frame["local_hour"] = local.dt.hour
    frame["weather_available"] = available

    return frame


def daily_metrics(
    frame: pd.DataFrame
) -> pd.DataFrame:

    daily = frame.groupby(
        "local_date",
        as_index=False
    ).agg(
        energy_kwh=("energy_kwh", "sum"),
        readings=("energy_kwh", "size"),
        weather_readings=("weather_available", "sum"),
        mean_temperature_c=("temperature_c", "mean"),
        peak_power_kw=("average_power_kw", "max")
    )

    daily["expected_readings"] = (
        daily["local_date"].map(expected_intervals)
    )

    daily["complete"] = daily["readings"].eq(
        daily["expected_readings"]
    )

    daily["weather_complete"] = (
        daily["complete"]
        & daily["weather_readings"].eq(
            daily["expected_readings"]
        )
    )

    return daily


def compare_years(daily: pd.DataFrame):

    complete = daily.loc[
        daily["complete"]
    ].copy()

    complete["year"] = complete[
        "local_date"
    ].map(lambda day: day.year)

    complete["month_day"] = complete[
        "local_date"
    ].map(lambda day: day.strftime("%m-%d"))

    pivot = complete.pivot(
        index="month_day",
        columns="year",
        values="energy_kwh"
    )

    if not {2025, 2026}.issubset(pivot.columns):
        return None

    paired = pivot[[2025, 2026]].dropna()

    if paired.empty:
        return None

    old, new = paired.sum()

    return {
        "days_per_year": len(paired),
        "2025_kwh": round(float(old), 2),
        "2026_kwh": round(float(new), 2),
        "change_pct": (
            round(float((new / old - 1) * 100), 2)
            if old else None
        )
    }


def summarize(
    frame: pd.DataFrame,
    daily: pd.DataFrame
) -> dict:

    covered = daily.loc[
        daily["weather_complete"]
    ]

    correlation = None

    if (
        len(covered) >= 2
        and covered["mean_temperature_c"].nunique() > 1
        and covered["energy_kwh"].nunique() > 1
    ):
        correlation = round(
            float(
                covered["energy_kwh"].corr(
                    covered["mean_temperature_c"]
                )
            ),
            4
        )

    overnight = frame.loc[
        frame["local_hour"] < 5,
        "average_power_kw"
    ]

    peak = frame.loc[
        frame["average_power_kw"].idxmax()
    ]

    return {
        "readings": len(frame),

        "total_energy_kwh": round(
            float(frame["energy_kwh"].sum()), 2
        ),

        "complete_days": int(
            daily["complete"].sum()
        ),

        "complete_weather_days": len(covered),

        "peak_15min_average_kw": float(
            peak["average_power_kw"]
        ),

        "peak_timestamp_utc": peak[
            "timestamp_utc"
        ].isoformat(),

        "overnight_p10_kw": (
            round(float(overnight.quantile(0.1)), 3)
            if not overnight.empty else None
        ),

        "daily_temperature_correlation": correlation,

        "year_comparison": compare_years(daily)
    }


def build_reports(frame: pd.DataFrame):

    frame = prepare(frame)
    daily = daily_metrics(frame)

    monthly = daily.assign(
        month=daily["local_date"].map(
            lambda day: day.strftime("%Y-%m")
        )
    ).groupby(
        "month",
        as_index=False
    ).agg(
        energy_kwh=("energy_kwh", "sum"),
        observed_days=("local_date", "size"),
        complete_days=("complete", "sum")
    )

    hourly = frame.groupby(
        "local_hour",
        as_index=False
    ).agg(
        mean_power_kw=("average_power_kw", "mean"),
        readings=("energy_kwh", "size")
    )

    weather = frame.loc[
        frame["weather_available"]
    ].copy()

    weather["temperature_band_c"] = pd.cut(
        weather["temperature_c"],
        bins=[
            -np.inf, 0, 10, 18.3,
            25, 30, 35, np.inf
        ],
        right=False,
        labels=[
            "below 0",
            "0 to <10",
            "10 to <18.3",
            "18.3 to <25",
            "25 to <30",
            "30 to <35",
            "35 and above"
        ]
    )

    temperature = weather.groupby(
        "temperature_band_c",
        observed=True,
        as_index=False
    ).agg(
        mean_power_kw=("average_power_kw", "mean"),
        readings=("energy_kwh", "size")
    )

    return summarize(frame, daily), {
        "daily": daily,
        "monthly": monthly,
        "hourly_profile": hourly,
        "temperature_profile": temperature
    }


def main():

    parser = argparse.ArgumentParser(
        description="Generate household energy analytics"
    )

    parser.add_argument(
        "--input",
        default="data/processed/enriched_readings.csv"
    )

    parser.add_argument(
        "--output-dir",
        default="data/processed/analytics"
    )

    args = parser.parse_args()

    summary, reports = build_reports(
        pd.read_csv(args.input)
    )

    output = Path(args.output_dir)

    for name, report in reports.items():
        atomic_write(
            output / f"{name}.csv",
            lambda file: report.to_csv(
                file, index=False
            )
        )

    atomic_write(
        output / "summary.json",
        lambda file: json.dump(
            summary,
            file,
            indent=2,
            allow_nan=False
        )
    )

    print(json.dumps(
        summary,
        indent=2,
        allow_nan=False
    ))


if __name__ == "__main__":
    main()
