# 06 - Real Data Notes

## Primary data source direction

Use GISTDA PM2.5 for Thailand area-level PM2.5 data.

Useful data resources mentioned by GISTDA Open Data include:

- PM2.5 at lat/lon
- PM2.5 by province
- PM2.5 by district
- PM2.5 by subdistrict
- 24-hour historical PM2.5 by province/district/subdistrict
- PM2.5 forecast resources

The dataset is JSON, public, and indicates hourly update frequency.

## Optional station layer

Use Air4Thai as an optional station-point layer.

Expected value:

```text
station_id
station_name
lat
lon
pm25
aqi
observed_at
```

## Important rule

Do not make the first demo depend on real API availability.

Use this order:

1. Synthetic data works.
2. Air4Thai optional collector works.
3. GISTDA collector works.
4. Replace sample polygons with official boundaries.
5. Add replay mode for historical data.

## Replay mode idea

For a better demo, store 24 hours of PM2.5 data and replay it faster:

```text
1 hour of real data = 30 seconds in demo
```

This makes the map update visibly during presentation.
