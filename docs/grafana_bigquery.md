# Grafana + BigQuery: quick setup

1. In Google Cloud Console create a BigQuery dataset (ID matches `.env` `BIGQUERY_DATASET`).
2. Ensure the Grafana instance has a service account or user credential with `bigquery.jobs.create` and `bigquery.readsessions.create` permissions. For Grafana Cloud or self-hosted Grafana, you can use a service account JSON key.
3. In Grafana, add a new Data Source -> BigQuery. Provide the GCP project and either Application Default Credentials (if Grafana runs in GCP) or upload the service-account JSON.
4. Test the connection.
5. Create a dashboard and panels using SQL queries against `your_project.your_dataset.alerts`.

Example query (count events by source over last 7 days):

```sql
SELECT
  source,
  COUNT(1) AS events
FROM `YOUR_PROJECT.YOUR_DATASET.alerts`
WHERE TIMESTAMP(timestamp) >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 7 DAY)
GROUP BY source
ORDER BY events DESC
```

Panels you might create
- Time series: event counts over time (by event_type or source).
- Map panel: latitude/longitude points for events.
- Table: recent events with description and link to source.
