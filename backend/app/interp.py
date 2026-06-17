"""Inverse-distance-weighted (IDW) interpolation of PM2.5 over Thailand.

Turns the sparse station points into a smooth continuous field:
- ``render_surface_png`` produces a colored RGBA raster for the map overlay.
- ``interpolate_point`` returns the value at any lat/lon (click-anywhere).

Distances are computed in degrees with a cos(lat) correction on longitude so the
weighting is roughly isotropic on the ground. IDW power is 2.
"""

from __future__ import annotations

import io
import math
from typing import Any

import numpy as np
from PIL import Image

# Surface render extent — must match the frontend image-source coordinates.
# Padded well beyond the station/country extent (~1.6 deg margin, larger than
# _FAR_DEG) so the coverage fade reaches full transparency BEFORE the image
# edge — otherwise the rectangular PNG boundary shows as a hard straight edge.
BBOX = {"west": 95.7, "south": 4.0, "east": 107.3, "north": 22.1}

# Output raster size. Height tracks the bbox aspect ratio so cells stay square-ish.
GRID_W = 360
GRID_H = int(GRID_W * (BBOX["north"] - BBOX["south"]) / (BBOX["east"] - BBOX["west"]))  # ~567

IDW_POWER = 2.0
# Smoothing length (degrees). Folded into the IDW weight as 1/(dist^2 + SMOOTH^2)
# so a station no longer spikes to its own value at its location (kills the
# "bullseye" artifact). ~0.12 deg ≈ 13 km.
_SMOOTH = 0.12
_EPS = _SMOOTH * _SMOOTH
# Gaussian blur sigma (pixels) applied to the field + coverage for a smooth,
# weather-map look instead of cellular IDW boundaries.
_BLUR_SIGMA = GRID_W * 0.03  # ~9.6 px
_LAT_MID = math.cos(math.radians((BBOX["north"] + BBOX["south"]) / 2))

# PM2.5 -> RGB color stops (µg/m³). Matches the risk thresholds used elsewhere.
_COLOR_STOPS = [
    (0.0, (46, 204, 113)),     # good - green
    (15.0, (160, 210, 80)),    # good/moderate edge
    (25.0, (241, 196, 15)),    # moderate - yellow
    (37.5, (230, 126, 34)),    # unhealthy-sensitive - orange
    (75.0, (231, 76, 60)),     # unhealthy - red
    (150.0, (142, 68, 173)),   # very unhealthy - purple
]


def risk_level(pm25: float) -> str:
    if pm25 <= 15:
        return "good"
    if pm25 <= 25:
        return "moderate"
    if pm25 <= 37.5:
        return "unhealthy-sensitive"
    if pm25 <= 75:
        return "unhealthy"
    return "very-unhealthy"


def _gaussian_blur(a: np.ndarray, sigma: float) -> np.ndarray:
    """Separable Gaussian blur (edge-padded), dependency-free."""
    if sigma <= 0:
        return a
    radius = max(1, int(round(sigma * 3)))
    xs = np.arange(-radius, radius + 1)
    k = np.exp(-(xs * xs) / (2.0 * sigma * sigma))
    k /= k.sum()

    ap = np.pad(a, ((0, 0), (radius, radius)), mode="edge")
    tmp = np.zeros_like(a)
    for i, kv in enumerate(k):
        tmp += kv * ap[:, i : i + a.shape[1]]

    ap2 = np.pad(tmp, ((radius, radius), (0, 0)), mode="edge")
    out = np.zeros_like(a)
    for i, kv in enumerate(k):
        out += kv * ap2[i : i + a.shape[0], :]
    return out


def _colorize(values: np.ndarray) -> np.ndarray:
    """Map a 2D array of PM2.5 values to an (H, W, 3) uint8 RGB array."""
    stops = _COLOR_STOPS
    xs = np.array([s[0] for s in stops])
    r = np.interp(values, xs, [s[1][0] for s in stops])
    g = np.interp(values, xs, [s[1][1] for s in stops])
    b = np.interp(values, xs, [s[1][2] for s in stops])
    rgb = np.stack([r, g, b], axis=-1)
    return np.clip(rgb, 0, 255).astype(np.uint8)


# Alpha fade so the surface hugs station coverage (the country) and fades out
# over the open sea / neighbouring countries where there is no data.
_NEAR_DEG = 0.5   # full opacity within this distance (deg-equiv) of a station
_FAR_DEG = 1.2    # fully transparent beyond this distance (< bbox margin)


def _idw_grid(stations: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray]:
    """IDW PM2.5 field + nearest-station distance over the bbox grid.

    Returns (field, nearest_dist), each shaped (GRID_H, GRID_W).
    """
    lons = np.linspace(BBOX["west"], BBOX["east"], GRID_W)
    lats = np.linspace(BBOX["north"], BBOX["south"], GRID_H)  # row 0 = north
    grid_lon, grid_lat = np.meshgrid(lons, lats)

    num = np.zeros((GRID_H, GRID_W), dtype=np.float64)
    den = np.zeros((GRID_H, GRID_W), dtype=np.float64)
    nearest = np.full((GRID_H, GRID_W), np.inf, dtype=np.float64)
    for s in stations:
        dlon = (grid_lon - s["lon"]) * _LAT_MID
        dlat = grid_lat - s["lat"]
        dist2 = dlon * dlon + dlat * dlat
        w = 1.0 / np.power(dist2 + _EPS, IDW_POWER / 2.0)
        num += w * s["pm25"]
        den += w
        nearest = np.minimum(nearest, dist2)
    return num / den, np.sqrt(nearest)


def render_surface_png(stations: list[dict[str, Any]], alpha: int = 220) -> bytes:
    """Render the interpolated field to a PNG byte string (RGBA), faded by coverage."""
    if not stations:
        img = Image.new("RGBA", (GRID_W, GRID_H), (0, 0, 0, 0))
    else:
        field, nearest = _idw_grid(stations)
        field = _gaussian_blur(field, _BLUR_SIGMA)
        coverage = np.clip((_FAR_DEG - nearest) / (_FAR_DEG - _NEAR_DEG), 0.0, 1.0)
        coverage = _gaussian_blur(coverage, _BLUR_SIGMA)  # smooth the scalloped edge
        rgb = _colorize(field)
        a = (coverage * alpha).astype(np.uint8)[:, :, None]
        rgba = np.concatenate([rgb, a], axis=-1)
        img = Image.fromarray(rgba, mode="RGBA")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def interpolate_point(stations: list[dict[str, Any]], lat: float, lon: float) -> dict[str, Any]:
    """IDW value at a single point, plus the nearest station."""
    if not stations:
        return {"pm25": None, "risk_level": "no-data", "nearest": None}

    num = 0.0
    den = 0.0
    nearest = None
    nearest_d2 = float("inf")
    for s in stations:
        dlon = (lon - s["lon"]) * _LAT_MID
        dlat = lat - s["lat"]
        dist2 = dlon * dlon + dlat * dlat
        w = 1.0 / ((dist2 + _EPS) ** (IDW_POWER / 2.0))
        num += w * s["pm25"]
        den += w
        if dist2 < nearest_d2:
            nearest_d2 = dist2
            nearest = s

    pm25 = round(num / den, 1)
    # degrees -> km (rough): 1 deg latitude ~111 km
    nearest_km = round(math.sqrt(nearest_d2) * 111.0, 1) if nearest else None
    return {
        "pm25": pm25,
        "risk_level": risk_level(pm25),
        "nearest": {
            "station_id": nearest["station_id"],
            "station_name": nearest["station_name"],
            "pm25": float(nearest["pm25"]),
            "distance_km": nearest_km,
        }
        if nearest
        else None,
    }
