
import argparse
import json

from pathlib import Path

import numpy as np
import pandas as pd

from sklearn.linear_model import LinearRegression

from src.processing.analytics import (
    prepare,
    daily_metrics
)

from src.storage import atomic_write


BASE_C = 18.3

FEATURES = [
    "hours",
    "heating_degree_hours",
    "cooling_degree_hours"
]


def daily_features(
    frame: pd.DataFrame
) -> pd.DataFrame:

    frame = prepare(frame)
    daily = daily_metrics(frame)

    frame["heating_degree_hours"] = (
        BASE_C - frame["temperature_c"]
    ).clip(lower=0) * 0.25

    frame["cooling_degree_hours"] = (
        frame["temperature_c"] - BASE_C
    ).clip(lower=0) * 0.25

    degree = frame.groupby(
        "local_date",
        as_index=False
    ).agg(
        heating_degree_hours=(
            "heating_degree_hours", "sum"
        ),
        cooling_degree_hours=(
            "cooling_degree_hours", "sum"
        )
    )

    daily = daily.merge(
        degree,
        on="local_date",
        validate="one_to_one"
    )

    daily = daily.loc[
        daily["weather_complete"]
    ].copy()

    daily["hours"] = (
        daily["expected_readings"] / 4
    )

    return daily[
        ["local_date", "energy_kwh", *FEATURES]
    ]


def fit_baseline(
    daily: pd.DataFrame,
    train_year: int = 2025,
    test_year: int = 2026
):

    if train_year >= test_year:
        raise ValueError(
            "Training must precede evaluation"
        )

    daily = daily.copy()

    daily["local_date"] = pd.to_datetime(
        daily["local_date"]
    )

    if (
        daily["local_date"].isna().any()
        or daily["local_date"].duplicated().any()
    ):
        raise ValueError("Invalid daily dates")

    values = daily[
        ["energy_kwh", *FEATURES]
    ].to_numpy(dtype=float)

    if (
        not np.isfinite(values).all()
        or (values < 0).any()
    ):
        raise ValueError("Invalid daily values")

    daily["year"] = (
        daily["local_date"].dt.year
    )

    daily["month_day"] = (
        daily["local_date"].dt.strftime("%m-%d")
    )

    train = daily.loc[
        daily["year"].eq(train_year)
    ].copy()

    test = daily.loc[
        daily["year"].eq(test_year)
    ].copy()

    if (
        len(train) < 30
        or np.linalg.matrix_rank(
            train[FEATURES].to_numpy()
        ) < len(FEATURES)
        or test.empty
    ):
        raise ValueError(
            "Insufficient data for baseline"
        )

    model = LinearRegression(
        fit_intercept=False,
        positive=True
    )

    model.fit(
        train[FEATURES],
        train["energy_kwh"]
    )

    for subset in (train, test):

        subset["expected_kwh"] = model.predict(
            subset[FEATURES]
        )

    test["outside_training_range"] = (
        test[FEATURES].lt(
            train[FEATURES].min()
        )
        | test[FEATURES].gt(
            train[FEATURES].max()
        )
    ).any(axis=1)

    paired = test.merge(
        train[
            [
                "month_day",
                "energy_kwh",
                "expected_kwh"
            ]
        ].rename(columns={
            "energy_kwh": "prior_actual_kwh",
            "expected_kwh": "prior_expected_kwh"
        }),

        on="month_day",
        how="inner",
        validate="one_to_one"
    ).sort_values("local_date")

    if paired.empty:
        raise ValueError("No comparable dates")

    paired["residual_kwh"] = (
        paired["energy_kwh"]
        - paired["expected_kwh"]
    )

    observed = float(
        paired["energy_kwh"].sum()
        - paired["prior_actual_kwh"].sum()
    )

    modeled = float(
        paired["expected_kwh"].sum()
        - paired["prior_expected_kwh"].sum()
    )

    prior_residual = (
        paired["prior_actual_kwh"]
        - paired["prior_expected_kwh"]
    )

    summary = {
        "training_year": train_year,
        "evaluation_year": test_year,

        "training_days": len(train),
        "evaluation_days": len(paired),

        "base_temperature_c": BASE_C,

        "coefficients": dict(
            zip(FEATURES, map(float, model.coef_))
        ),

        "prior_actual_kwh": round(
            float(paired["prior_actual_kwh"].sum()),
            2
        ),

        "evaluation_actual_kwh": round(
            float(paired["energy_kwh"].sum()),
            2
        ),

        "evaluation_expected_kwh": round(
            float(paired["expected_kwh"].sum()),
            2
        ),

        "observed_change_kwh": round(observed, 2),

        "modeled_weather_and_day_length_change_kwh":
            round(modeled, 2),

        "unexplained_change_kwh":
            round(observed - modeled, 2),

        "prior_residual_kwh": round(
            float(prior_residual.sum()),
            2
        ),

        "evaluation_residual_kwh": round(
            float(paired["residual_kwh"].sum()),
            2
        ),

        "evaluation_mae_kwh": round(
            float(
                paired["residual_kwh"].abs().mean()
            ),
            3
        ),

        "evaluation_rmse_kwh": round(
            float(np.sqrt(
                (paired["residual_kwh"] ** 2).mean()
            )),
            3
        ),

        "same_date_naive_mae_kwh": round(
            float(
                (
                    paired["energy_kwh"]
                    - paired["prior_actual_kwh"]
                ).abs().mean()
            ),
            3
        ),

        "outside_training_range_days": int(
            paired["outside_training_range"].sum()
        )
    }

    return summary, paired


def main():

    parser = argparse.ArgumentParser(
        description="Train weather-adjusted energy baseline"
    )

    parser.add_argument(
        "--input",
        default="data/processed/enriched_readings.csv"
    )

    parser.add_argument(
        "--output-dir",
        default="data/processed/models/baseline"
    )

    parser.add_argument(
        "--train-year",
        type=int,
        default=2025
    )

    parser.add_argument(
        "--test-year",
        type=int,
        default=2026
    )

    args = parser.parse_args()

    daily = daily_features(
        pd.read_csv(args.input)
    )

    summary, predictions = fit_baseline(
        daily,
        args.train_year,
        args.test_year
    )

    output = Path(args.output_dir)

    atomic_write(
        output / "predictions.csv",
        lambda file: predictions.to_csv(
            file, index=False
        )
    )

    atomic_write(
        output / "metrics.json",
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
