# API choices and notes

Suggested public APIs from the `public-apis` catalog that are well suited for a Global ECO Alert Monitoring System:

- NASA EONET (Natural Event Tracker)
  - Endpoint: `https://eonet.gsfc.nasa.gov/api/v3/events`
  - Provides global natural events (fires, storms, volcanoes, etc.). No API key required and good for event-based alerts.

- OpenAQ
  - Endpoint: `https://api.openaq.org/v2/latest`
  - Global air-quality measurements (PM2.5, PM10, O3, etc.). Some rate limits apply; no key for basic use.

- USGS Earthquake API
  - Endpoint: `https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson`
  - Real-time earthquake feeds (magnitude, location, time).

- OpenWeatherMap (optional)
  - Requires API key for many endpoints; can provide weather alerts and conditions useful for correlating events.

Notes
- Start with EONET + OpenAQ + USGS for high-value, no-key or low-key onboarding.
- For more specialized datasets (forest loss, fire hotspots, flood maps) consider integrating additional sources later.
