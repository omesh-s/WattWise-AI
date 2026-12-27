# Energy Readings Data Contract

Version: 1.0

## Source

CoServ Green Button electricity consumption exports.

## Granularity

One reading per 15-minute interval.

## Schema

| Column | Type | Description |
|---|---|---|
| timestamp_utc | Timestamp | UTC interval start |
| timestamp_local | Timestamp | Interval start with local UTC offset |
| energy_kwh | Decimal | Energy consumed during the interval |
| average_power_kw | Decimal | Average power during the interval |

## Validation Rules

- UTC timestamps must be unique and chronological.
- Consecutive readings must be 15 minutes apart.
- Energy consumption must be finite and non-negative.
- Identical duplicate readings may be removed.
- Conflicting duplicate readings must be rejected.
- Average power must equal energy_kwh multiplied by 4.
- Daylight saving time transitions must preserve
  chronological continuity.

## Privacy

Household identifiers, raw exports, and processed
household datasets must not be published.

## Failure Handling

Invalid input must cause ingestion to fail.
An existing valid output must be preserved if
writing fails.


## Weather-Enriched Energy Dataset

Weather source: Open-Meteo Historical Weather API,
using the ERA5-Land reanalysis model.

Source documentation:
https://open-meteo.com/en/docs/historical-weather-api

Weather data is licensed under CC BY 4.0 and is
attributed to Open-Meteo and its upstream data providers.

### Transformation Rules

- Join electricity and weather data by UTC hour.
- Preserve every electricity reading.
- Reject duplicate source timestamps.
- Preserve total electricity consumption.
- Flag unavailable weather instead of imputing values.
- Derive calendar features using America/Chicago.
- Use 18.3 degrees Celsius as the initial reference
  temperature for heating and cooling features.

### Machine Learning Considerations

Historical weather measurements support retrospective
analysis. Forecasting future electricity usage must
use weather forecasts available at prediction time
to prevent data leakage.