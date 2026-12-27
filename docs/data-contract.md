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