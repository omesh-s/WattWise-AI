# Weather-Adjusted Energy Baseline

## Objective

Estimate expected household electricity consumption
under historical energy usage behavior and observed
weather conditions.

## Model

Non-negative linear regression with three features:

- Hours in the day.
- Heating degree hours.
- Cooling degree hours.

The initial reference temperature is 18.3 degrees
Celsius.

## Training and Evaluation

Train on complete 2025 electricity and weather days.
Evaluate on complete 2026 days with equivalent calendar
dates available in the training year.

Evaluation targets are excluded from model fitting.

## Evaluation Metrics

- Mean Absolute Error (MAE).
- Root Mean Squared Error (RMSE).
- Same-date historical baseline MAE.
- Consumption residuals.
- Out-of-training-range feature counts.

## Limitations

This is a retrospective explanatory model and not an
operational electricity forecast.

Observed weather is used to estimate historical
consumption. Future forecasting must use weather
forecasts available at prediction time.

The unexplained consumption change may reflect
occupancy, appliance usage, behavioral changes,
model error, or other unmeasured factors.

Unexplained consumption must not be interpreted as
confirmed energy waste or achievable savings.