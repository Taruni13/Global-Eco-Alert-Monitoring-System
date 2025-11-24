#!/usr/bin/env python3
"""Upload `data/cleaned_alerts.csv` to BigQuery.

Usage:
  1. Ensure `GOOGLE_APPLICATION_CREDENTIALS` points to your service account JSON, or ADC is configured.
  2. Set `GCP_PROJECT`, `BIGQUERY_DATASET`, and `BIGQUERY_TABLE` in environment or `.env`.
  3. Run: `python scripts/upload_local_csv.py`
"""
import os
from pathlib import Path
import sys
import pandas as pd
from dotenv import load_dotenv

load_dotenv()

GCP_PROJECT = os.getenv("GCP_PROJECT")
BIGQUERY_DATASET = os.getenv("BIGQUERY_DATASET", "eco_alerts_dataset")
BIGQUERY_TABLE = os.getenv("BIGQUERY_TABLE", "alerts")


def main():
    csv_path = Path("data/cleaned_alerts.csv")
    if not csv_path.exists():
        print(f"Cleaned CSV not found at {csv_path}. Run `python scripts/clean_local.py` first.")
        sys.exit(1)

    if not GCP_PROJECT:
        print("Environment variable GCP_PROJECT not set. Set it in .env or the environment.")
        sys.exit(1)

    try:
        from google.cloud import bigquery
    except Exception as e:
        print("google-cloud-bigquery is not installed in this environment.")
        print("Install with: pip install google-cloud-bigquery")
        raise

    print(f"Loading {csv_path} into BigQuery {GCP_PROJECT}.{BIGQUERY_DATASET}.{BIGQUERY_TABLE}")
    df = pd.read_csv(csv_path)

    client = bigquery.Client(project=GCP_PROJECT)

    # Ensure dataset exists
    ds_ref = client.dataset(BIGQUERY_DATASET)
    try:
        client.get_dataset(ds_ref)
    except Exception:
        dataset = bigquery.Dataset(ds_ref)
        dataset.location = os.getenv("BIGQUERY_LOCATION", "US")
        client.create_dataset(dataset, exists_ok=True)
        print(f"Created dataset {BIGQUERY_DATASET}")

    table_id = f"{client.project}.{BIGQUERY_DATASET}.{BIGQUERY_TABLE}"

    job_config = bigquery.LoadJobConfig(
        write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
        autodetect=True,
    )

    job = client.load_table_from_dataframe(df, table_id, job_config=job_config)
    job.result()
    print(f"Loaded {job.output_rows} rows into {table_id}")


if __name__ == "__main__":
    main()
