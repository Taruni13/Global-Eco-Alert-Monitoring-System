#!/usr/bin/env python3
"""Fetch environmental events from public APIs, clean, and load to BigQuery."""
import os
import time
import json
from typing import List, Dict, Any

import requests
import pandas as pd
from google.cloud import bigquery
from dotenv import load_dotenv

load_dotenv()

GCP_PROJECT = os.getenv("GCP_PROJECT")
BIGQUERY_DATASET = os.getenv("BIGQUERY_DATASET", "eco_alerts_dataset")
BIGQUERY_TABLE = os.getenv("BIGQUERY_TABLE", "alerts")
BIGQUERY_LOCATION = os.getenv("BIGQUERY_LOCATION", "US")

USER_AGENT = "geo-eco-alerts/1.0 (+https://example.org)"

HEADERS = {"User-Agent": USER_AGENT}


def fetch_eonet(days: int = 30) -> List[Dict[str, Any]]:
    url = "https://eonet.gsfc.nasa.gov/api/v3/events"
    params = {"days": days}
    r = requests.get(url, params=params, headers=HEADERS, timeout=30)
    r.raise_for_status()
    data = r.json()
    events = []
    for e in data.get("events", []):
        event_id = e.get("id") or e.get("title")
        for geom in e.get("geometry", []):
            # prefer magnitude values if present in geometry
            magnitude = geom.get("magnitudeValue") or geom.get("mag") or None
            magnitude_unit = geom.get("magnitudeUnit") or None
            # join category titles if present; fallback to event title
            categories = e.get("categories") or []
            if categories:
                cat_titles = [c.get("title") for c in categories if c.get("title")]
                event_type = ", ".join(cat_titles) if cat_titles else e.get("title")
            else:
                event_type = e.get("title")
            evt = {
                "source": "eonet",
                "event_id": event_id,
                "event_type": event_type,
                "title": e.get("title"),
                "timestamp": geom.get("date"),
                "latitude": (geom.get("coordinates") or [None, None])[1] if geom.get("type") == "Point" else None,
                "longitude": (geom.get("coordinates") or [None, None])[0] if geom.get("type") == "Point" else None,
                "magnitude": magnitude,
                "unit": magnitude_unit,
                "raw": json.dumps(e),
            }
            events.append(evt)
    return events


def fetch_open_meteo_sample(cities: List[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Fetch air-quality samples from Open-Meteo for a list of city coordinates.
    Lightweight fallback to populate some AQ records when OpenAQ is unavailable.
    Cities should be a list of dicts: {"name": "City", "lat": 0.0, "lon": 0.0}.
    """
    if cities is None:
        cities = [
            {"name": "London", "lat": 51.5072, "lon": -0.1276},
            {"name": "Delhi", "lat": 28.7041, "lon": 77.1025},
            {"name": "Beijing", "lat": 39.9042, "lon": 116.4074},
            {"name": "Los Angeles", "lat": 34.0522, "lon": -118.2437},
            {"name": "Sao Paulo", "lat": -23.5505, "lon": -46.6333},
            {"name": "Sydney", "lat": -33.8688, "lon": 151.2093},
        ]

    out = []
    for c in cities:
        try:
            url = "https://air-quality-api.open-meteo.com/v1/air-quality"
            params = {"latitude": c["lat"], "longitude": c["lon"], "hourly": "pm10,pm2_5"}
            r = requests.get(url, params=params, headers=HEADERS, timeout=30)
            r.raise_for_status()
            data = r.json()
            # pick latest hourly index (if available)
            hourly = data.get("hourly", {})
            times = hourly.get("time") or []
            pm25 = hourly.get("pm2_5") or []
            pm10 = hourly.get("pm10") or []
            if not times:
                continue
            latest_idx = len(times) - 1
            ts = times[latest_idx]
            evt = {
                "source": "open_meteo",
                "event_id": f"open_meteo_{c['name']}_{ts}",
                "event_type": "pm2_5",
                "title": c["name"],
                "timestamp": ts,
                "latitude": c["lat"],
                "longitude": c["lon"],
                "value": pm25[latest_idx] if len(pm25) > latest_idx else None,
                "unit": "µg/m3",
                "raw": json.dumps(data),
            }
            out.append(evt)
            # include pm10 as separate record if present
            if len(pm10) > latest_idx:
                evt2 = evt.copy()
                evt2["event_id"] = f"open_meteo_{c['name']}_{ts}_pm10"
                evt2["event_type"] = "pm10"
                evt2["value"] = pm10[latest_idx]
                out.append(evt2)
        except Exception:
            continue
    return out


def fetch_openaq(limit: int = 100) -> List[Dict[str, Any]]:
    # Try the v2 endpoint first; if it's removed (410) or fails, try legacy v1 endpoints.
    endpoints = [
        ("https://api.openaq.org/v2/latest", {"limit": limit}),
        ("https://api.openaq.org/v1/latest", {"limit": limit}),
        ("https://api.openaq.org/v1/measurements", {"limit": limit}),
    ]

    out = []
    data = None
    for url, params in endpoints:
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=30)
            # If endpoint returns 410 or similar, try next
            if r.status_code == 410:
                continue
            r.raise_for_status()
            data = r.json()
            # Found usable data
            break
        except requests.HTTPError as e:
            # try next endpoint
            continue
        except Exception:
            continue

    if not data:
        # try open-meteo fallback for some sample cities
        try:
            return fetch_open_meteo_sample()
        except Exception:
            raise RuntimeError("OpenAQ fetch failed for all known endpoints and fallback also failed")

    # Normalize a couple of possible API shapes
    results = data.get("results") if isinstance(data, dict) else None
    if not results and isinstance(data, list):
        results = data

    if not results:
        return out

    for rec in results:
        # v2 format: measurements under rec['measurements'] and coordinates under rec['coordinates']
        measurements = rec.get("measurements") or rec.get("measurements")
        coords = rec.get("coordinates") or rec.get("coordinates")
        # older v1 responses sometimes embed parameter/value at top level
        if measurements:
            for m in measurements:
                evt = {
                    "source": "openaq",
                    "event_id": f"openaq_{rec.get('location') or rec.get('city')}_{m.get('parameter')}_{m.get('lastUpdated') or m.get('date')}",
                    "event_type": m.get("parameter"),
                    "title": rec.get("location") or rec.get("city"),
                    "timestamp": m.get("lastUpdated") or m.get("date"),
                    "latitude": (coords or {}).get("latitude") if isinstance(coords, dict) else None,
                    "longitude": (coords or {}).get("longitude") if isinstance(coords, dict) else None,
                    "value": m.get("value"),
                    "unit": m.get("unit"),
                    "raw": json.dumps(rec),
                }
                out.append(evt)
        else:
            # Try to extract common fields
            evt = {
                "source": "openaq",
                "event_id": f"openaq_{rec.get('location') or rec.get('city')}_{rec.get('parameter')}_{rec.get('date')}",
                "event_type": rec.get("parameter"),
                "title": rec.get("location") or rec.get("city"),
                "timestamp": rec.get("date") or rec.get("lastUpdated"),
                "latitude": (coords or {}).get("latitude") if isinstance(coords, dict) else None,
                "longitude": (coords or {}).get("longitude") if isinstance(coords, dict) else None,
                "value": rec.get("value"),
                "unit": rec.get("unit"),
                "raw": json.dumps(rec),
            }
            out.append(evt)

    return out


def fetch_usgs_all_day() -> List[Dict[str, Any]]:
    url = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    data = r.json()
    out = []
    for feat in data.get("features", []):
        props = feat.get("properties", {})
        geom = feat.get("geometry", {})
        coords = geom.get("coordinates", [None, None])
        evt = {
            "source": "usgs",
            "event_id": feat.get("id"),
            "event_type": "earthquake",
            "title": props.get("title"),
            "timestamp": pd.to_datetime(props.get("time", None), unit="ms").isoformat() if props.get("time") else None,
            "latitude": coords[1] if len(coords) > 1 else None,
            "longitude": coords[0] if len(coords) > 0 else None,
            "magnitude": props.get("mag"),
            "raw": json.dumps(feat),
        }
        out.append(evt)
    return out


def fetch_usgs_multi(feeds: List[str] = None) -> List[Dict[str, Any]]:
    """Fetch multiple USGS feeds (hour/day/week) and deduplicate by id."""
    if feeds is None:
        feeds = [
            "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_hour.geojson",
            "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson",
            "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_week.geojson",
        ]
    out = []
    seen = set()
    for url in feeds:
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
            r.raise_for_status()
            data = r.json()
            for feat in data.get("features", []):
                fid = feat.get("id")
                if fid in seen:
                    continue
                seen.add(fid)
                props = feat.get("properties", {})
                geom = feat.get("geometry", {})
                coords = geom.get("coordinates", [None, None])
                evt = {
                    "source": "usgs",
                    "event_id": fid,
                    "event_type": "earthquake",
                    "title": props.get("title"),
                    "timestamp": pd.to_datetime(props.get("time", None), unit="ms").isoformat() if props.get("time") else None,
                    "latitude": coords[1] if len(coords) > 1 else None,
                    "longitude": coords[0] if len(coords) > 0 else None,
                    "magnitude": props.get("mag"),
                    "raw": json.dumps(feat),
                }
                out.append(evt)
        except Exception:
            # continue on failure for a feed
            continue
    return out


def normalize_records(records: List[Dict[str, Any]]) -> pd.DataFrame:
    if not records:
        return pd.DataFrame()
    df = pd.json_normalize(records)
    # Ensure columns exist
    for c in ["source", "event_id", "event_type", "title", "timestamp", "latitude", "longitude", "raw", "value", "unit", "magnitude"]:
        if c not in df.columns:
            df[c] = None
    # Convert timestamp to RFC3339 / ISO
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    return df


def ensure_dataset(client: bigquery.Client, dataset_id: str):
    ds_ref = client.dataset(dataset_id)
    try:
        client.get_dataset(ds_ref)
    except Exception:
        dataset = bigquery.Dataset(ds_ref)
        dataset.location = BIGQUERY_LOCATION
        client.create_dataset(dataset, exists_ok=True)


def load_to_bigquery(df: pd.DataFrame, dataset: str, table: str):
    if df.empty:
        print("No records to upload")
        return
    client = bigquery.Client(project=GCP_PROJECT)
    ensure_dataset(client, dataset)
    table_id = f"{client.project}.{dataset}.{table}"
    job_config = bigquery.LoadJobConfig(
        write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
        autodetect=True,
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
    )
    # BigQuery client can load DataFrame directly
    job = client.load_table_from_dataframe(df, table_id, job_config=job_config)
    job.result()  # wait
    print(f"Loaded {job.output_rows} rows into {table_id}")


def main():
    print("Starting fetch and load pipeline")
    all_recs = []
    try:
        print("Fetching EONET events...")
        all_recs.extend(fetch_eonet(days=30))
    except Exception as e:
        print(f"EONET fetch failed: {e}")

    try:
        print("Fetching OpenAQ...")
        all_recs.extend(fetch_openaq(limit=200))
    except Exception as e:
        print(f"OpenAQ fetch failed: {e}")

    try:
        print("Fetching USGS earthquakes (day)...")
        # gather multiple USGS feeds for better coverage
        all_recs.extend(fetch_usgs_multi())
    except Exception as e:
        print(f"USGS fetch failed: {e}")

    df = normalize_records(all_recs)
    print(f"Prepared {len(df)} records")

    # Optional: add ingestion timestamp
    if not df.empty:
        df["ingested_at"] = pd.Timestamp.utcnow()

    # Load to BigQuery
    if not GCP_PROJECT:
        print("GCP_PROJECT not set; skipping BigQuery upload. Set GCP_PROJECT in environment or .env")
        return
    load_to_bigquery(df, BIGQUERY_DATASET, BIGQUERY_TABLE)


if __name__ == "__main__":
    main()
