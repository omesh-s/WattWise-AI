# WattWise AI

WattWise AI is an intelligent energy monitoring and
optimization platform that uses household smart meter
data to analyze electricity consumption, forecast usage,
detect anomalies, and recommend energy-saving strategies.

## Project Goals

- Build an automated energy data ingestion pipeline.
- Integrate historical electricity and weather data.
- Implement cloud data infrastructure using GCP
  and Azure Databricks.
- Develop machine learning models for forecasting
  and anomaly detection.
- Provide personalized energy-saving recommendations
  through a web application.

## Current Features

- CoServ Green Button CSV ingestion
- Recursive dataset discovery
- Time zone and daylight saving time normalization
- Duplicate removal and data validation
- Standardized CSV export
- Automated unit tests

## Setup

Install the required Python dependencies:

    python -m pip install -r requirements.txt

Place CoServ CSV exports in data/raw/ and run:

    python -m src.ingestion.coserv

Run automated tests:

    python -m unittest discover -s tests -v

## Data Privacy

Raw household electricity data and processed datasets
are excluded from version control to protect user privacy.