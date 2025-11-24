Global ECO Alert Monitoring System (Capstone)

This repository contains a scaffolded Python pipeline to fetch environmental alerts from public APIs, clean the data, and load it into Google BigQuery for visualization in Grafana.

Overview
- Fetch data from public APIs (NASA EONET, OpenAQ, USGS Earthquakes, optionally OpenWeatherMap).
- Clean and normalize with pandas.
- Upload to Google BigQuery using `google-cloud-bigquery`.
- Visualize via Grafana (connect to BigQuery datasource).

Quick start
1. Open this folder in VS Code.
2. Create a Python venv and install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

3. Create a Google Cloud service account with BigQuery access and download the JSON key. Set `GOOGLE_APPLICATION_CREDENTIALS` to the key path:

```bash
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/service-account.json"
```

4. Copy `.env.example` to `.env` and update values (dataset, table, API keys if needed).
5. Run the fetch+load script to pull a small sample and load to BigQuery:

```bash
python scripts/fetch_and_load.py
```

Files
- `scripts/fetch_and_load.py`: fetch, clean, and upload pipeline.
- `docs/api_choices.md`: rationale and API details.
- `docs/grafana_bigquery.md`: steps to connect Grafana to BigQuery and create example panels.

Next steps
- Add scheduling (Cloud Scheduler + Cloud Run or Cloud Functions).
- Add more APIs and richer schema mapping and deduplication.
