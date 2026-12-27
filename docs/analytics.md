# Energy Analytics

## Purpose

Generate reproducible household energy analytics from
validated electricity and weather datasets.

## Reports

- Daily electricity consumption and peak average power.
- Monthly electricity consumption and coverage.
- Average power by local hour.
- Average power by outdoor temperature range.
- Comparable year-over-year consumption statistics.

## Methodology

Daily aggregation uses America/Chicago local time.
Expected interval counts account for daylight saving
time transitions.

Year-over-year comparisons use matching calendar dates
from complete days in 2025 and 2026.

Temperature correlation uses only days with complete
electricity and weather coverage.

The overnight low-consumption indicator is the 10th
percentile of average power between midnight and 5 AM.

## Limitations

- Aggregate meter data cannot reliably identify
  individual appliances.
- Correlation does not establish causation.
- Overnight consumption is a baseload proxy.
- Peak power represents a 15-minute average.
- Historical weather availability may be delayed.
- Temperature-band comparisons are descriptive and
  do not control for occupancy or operating schedules.