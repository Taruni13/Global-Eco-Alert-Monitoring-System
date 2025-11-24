#!/usr/bin/env python3
"""Fetch a small sample, clean it, and write a local CSV for inspection in VS Code.

Run from project root:

    python scripts/clean_local.py

The script uses the fetchers in `scripts/fetch_and_load.py`.
"""
import os
import sys
from pathlib import Path
from typing import List

import pandas as pd

# When running this file directly (`python scripts/clean_local.py`), ensure project root
# is on sys.path so `scripts` package imports resolve correctly.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.fetch_and_load import (
    fetch_eonet,
    fetch_openaq,
    fetch_usgs_all_day,
    fetch_usgs_multi,
    fetch_open_meteo_sample,
    normalize_records,
)


def clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

    # Work on a copy to avoid SettingWithCopyWarning when mutating
    df = df.copy()

    # Convert timestamp to datetime
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")

    # Drop rows without a timestamp
    df = df.dropna(subset=["timestamp"])

    # Normalize strings
    for col in ["source", "event_type", "title"]:
        if col in df.columns:
            df[col] = df[col].astype(str)

    # Remove duplicates by source/event_id/timestamp
    if all(c in df.columns for c in ["source", "event_id", "timestamp"]):
        df = df.drop_duplicates(subset=["source", "event_id", "timestamp"])

    # Try to coerce lat/lon to numeric
    for c in ["latitude", "longitude"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")

    # Keep rows with either coordinates or a measurement value.
    # Also preserve USGS rows even if they do not have a 'value' column.
    has_coords = df["latitude"].notna() & df["longitude"].notna() if "latitude" in df.columns and "longitude" in df.columns else pd.Series([False] * len(df))
    has_value = ("value" in df.columns) and df["value"].notna()
    source_is_usgs = ("source" in df.columns) and (df["source"] == "usgs")
    if "value" in df.columns:
        df = df[has_coords | has_value | source_is_usgs]
    else:
        df = df[has_coords | source_is_usgs]

    # Add an ingestion timestamp
    df["cleaned_at"] = pd.Timestamp.utcnow()

    # Reorder columns (common fields first)
    cols = [c for c in ["source", "event_id", "event_type", "title", "timestamp", "latitude", "longitude", "value", "unit", "magnitude", "cleaned_at"] if c in df.columns]
    other = [c for c in df.columns if c not in cols]
    df = df[cols + other]

    # Standardize a numeric value column for visualization: prefer `value` (AQ), else `magnitude` (EONET/USGS)
    if "value" in df.columns or "magnitude" in df.columns:
        def choose_numeric(row):
            if pd.notna(row.get("value")):
                return row.get("value"), row.get("unit") if pd.notna(row.get("unit")) else None
            if pd.notna(row.get("magnitude")):
                return row.get("magnitude"), row.get("unit") if pd.notna(row.get("unit")) else None
            return None, None

        numeric_vals = df.apply(lambda r: choose_numeric(r), axis=1, result_type="expand")
        df["numeric_value"] = numeric_vals[0]
        df["numeric_unit"] = numeric_vals[1]

        # Put numeric columns near the front for convenience
        front = [c for c in ["numeric_value", "numeric_unit"] if c in df.columns]
        rest = [c for c in df.columns if c not in front]
        df = df[front + rest]

    return df


def main():
    print("Fetching sample data from APIs (EONET, OpenAQ, USGS)...")
    recs: List[dict] = []
    try:
        recs.extend(fetch_eonet(days=7))
    except Exception as e:
        print(f"Warning: EONET fetch failed: {e}")

    try:
        recs.extend(fetch_openaq(limit=100))
    except Exception as e:
        print(f"Warning: OpenAQ fetch failed: {e}")

    # Always include a set of Open-Meteo air-quality samples so `value` is populated
    try:
        recs.extend(fetch_open_meteo_sample())
    except Exception as e:
        print(f"Warning: Open-Meteo AQ fallback failed: {e}")

    try:
        # use multi-feed USGS collector
        recs.extend(fetch_usgs_multi())
    except Exception as e:
        print(f"Warning: USGS fetch failed: {e}")

    df = normalize_records(recs)
    print(f"Fetched {len(df)} raw records")

    cleaned = clean_dataframe(df)
    print(f"After cleaning: {len(cleaned)} records")

    os.makedirs("data", exist_ok=True)
    out = os.path.join("data", "cleaned_alerts.csv")
    # Keep only the columns the user requested (matching the screenshot):
    desired = ["source", "event_id", "event_type", "title", "timestamp", "latitude", "longitude", "magnitude"]
    keep = [c for c in desired if c in cleaned.columns]
    cleaned = cleaned[keep]

    cleaned.to_csv(out, index=False)
    print(f"Saved cleaned data to {out}")


if __name__ == "__main__":
    main()
