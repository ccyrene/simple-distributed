CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS areas (
  area_id TEXT PRIMARY KEY,
  area_name TEXT NOT NULL,
  area_type TEXT NOT NULL,
  geom geometry(MultiPolygon, 4326) NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_areas_geom ON areas USING GIST (geom);

CREATE TABLE IF NOT EXISTS pm25_station_latest (
  station_id TEXT PRIMARY KEY,
  station_name TEXT NOT NULL,
  source TEXT NOT NULL,
  pm25 NUMERIC NOT NULL,
  aqi INTEGER,
  observed_at TIMESTAMPTZ NOT NULL,
  processed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  geom geometry(Point, 4326) NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_station_latest_geom ON pm25_station_latest USING GIST (geom);

CREATE TABLE IF NOT EXISTS pm25_station_history (
  id BIGSERIAL PRIMARY KEY,
  station_id TEXT NOT NULL,
  station_name TEXT NOT NULL,
  source TEXT NOT NULL,
  pm25 NUMERIC NOT NULL,
  aqi INTEGER,
  observed_at TIMESTAMPTZ NOT NULL,
  processed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  geom geometry(Point, 4326) NOT NULL
);

CREATE TABLE IF NOT EXISTS pm25_area_latest (
  area_id TEXT PRIMARY KEY REFERENCES areas(area_id),
  pm25_avg NUMERIC NOT NULL,
  station_count INTEGER NOT NULL,
  risk_level TEXT NOT NULL,
  observed_at TIMESTAMPTZ NOT NULL,
  processed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS pm25_area_history (
  id BIGSERIAL PRIMARY KEY,
  area_id TEXT NOT NULL REFERENCES areas(area_id),
  pm25_avg NUMERIC NOT NULL,
  station_count INTEGER NOT NULL,
  risk_level TEXT NOT NULL,
  observed_at TIMESTAMPTZ NOT NULL,
  processed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE(area_id, observed_at)
);

CREATE TABLE IF NOT EXISTS jobs (
  job_id TEXT PRIMARY KEY,
  source TEXT NOT NULL,
  status TEXT NOT NULL,
  payload JSONB NOT NULL,
  error TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  processed_at TIMESTAMPTZ
);

INSERT INTO areas(area_id, area_name, area_type, geom) VALUES
('bangkok', 'Bangkok', 'demo_area', ST_Multi(ST_MakeEnvelope(100.35, 13.55, 100.85, 13.95, 4326))),
('chiang_mai', 'Chiang Mai', 'demo_area', ST_Multi(ST_MakeEnvelope(98.65, 18.55, 99.25, 19.15, 4326))),
('chiang_rai', 'Chiang Rai', 'demo_area', ST_Multi(ST_MakeEnvelope(99.45, 19.65, 100.25, 20.35, 4326))),
('lampang', 'Lampang', 'demo_area', ST_Multi(ST_MakeEnvelope(99.25, 18.05, 100.05, 18.75, 4326))),
('khon_kaen', 'Khon Kaen', 'demo_area', ST_Multi(ST_MakeEnvelope(102.35, 16.10, 103.15, 16.85, 4326))),
('chon_buri', 'Chon Buri', 'demo_area', ST_Multi(ST_MakeEnvelope(100.75, 12.75, 101.45, 13.45, 4326))),
('songkhla', 'Songkhla', 'demo_area', ST_Multi(ST_MakeEnvelope(100.25, 6.75, 101.05, 7.35, 4326))),
('phuket', 'Phuket', 'demo_area', ST_Multi(ST_MakeEnvelope(98.20, 7.75, 98.55, 8.20, 4326)))
ON CONFLICT (area_id) DO UPDATE SET
  area_name = EXCLUDED.area_name,
  area_type = EXCLUDED.area_type,
  geom = EXCLUDED.geom;
