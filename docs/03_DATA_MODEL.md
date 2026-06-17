# 03 - Data Model

## areas

Stores sample area polygons.

```sql
area_id TEXT PRIMARY KEY
area_name TEXT
area_type TEXT
geom geometry(Polygon, 4326)
```

POC default areas are simplified rectangles for:

- Bangkok
- Chiang Mai
- Chiang Rai
- Lampang
- Khon Kaen
- Chon Buri
- Songkhla
- Phuket

Replace these with official province/district polygons later.

## pm25_station_latest

Latest value per PM2.5 station.

```sql
station_id TEXT PRIMARY KEY
station_name TEXT
source TEXT
pm25 NUMERIC
aqi INTEGER
observed_at TIMESTAMPTZ
processed_at TIMESTAMPTZ
geom geometry(Point, 4326)
```

## pm25_station_history

Append-only station history.

```sql
id BIGSERIAL PRIMARY KEY
station_id TEXT
station_name TEXT
source TEXT
pm25 NUMERIC
aqi INTEGER
observed_at TIMESTAMPTZ
processed_at TIMESTAMPTZ
geom geometry(Point, 4326)
```

## pm25_area_latest

Latest aggregate by area.

```sql
area_id TEXT PRIMARY KEY
pm25_avg NUMERIC
station_count INTEGER
risk_level TEXT
observed_at TIMESTAMPTZ
processed_at TIMESTAMPTZ
```

## pm25_area_history

Historical aggregates by area and observed timestamp.

```sql
id BIGSERIAL PRIMARY KEY
area_id TEXT
pm25_avg NUMERIC
station_count INTEGER
risk_level TEXT
observed_at TIMESTAMPTZ
processed_at TIMESTAMPTZ
UNIQUE(area_id, observed_at)
```

## jobs

Tracks queue job lifecycle.

```sql
job_id TEXT PRIMARY KEY
source TEXT
status TEXT
payload JSONB
error TEXT
created_at TIMESTAMPTZ
processed_at TIMESTAMPTZ
```

## Risk levels

This POC uses simple PM2.5 thresholds:

```text
0 - 15       good
15 - 25      moderate
25 - 37.5    unhealthy-sensitive
37.5 - 75    unhealthy
> 75         very-unhealthy
```

These are demo thresholds. Confirm official thresholds before production use.
