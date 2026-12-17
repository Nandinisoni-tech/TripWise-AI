"""Interactive travel map: OpenStreetMap Nominatim geocoding + Folium rendering.

Coordinates always come from Nominatim (never from the AI model).
Distances are straight-line (haversine) estimates, not road routes.
"""

import json
import math
import threading
import time
from html import escape
from pathlib import Path
from urllib.parse import quote_plus

import folium
import requests
from folium.plugins import Fullscreen


NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
HEADERS = {"User-Agent": "AITravelPlanner/1.0 (educational travel planning demo)"}

CACHE_PATH = Path(__file__).parent / ".cache" / "geocode_cache.json"
MIN_INTERVAL = 1.1          # Nominatim usage policy: max 1 request/second
MAX_DISTANCE_KM = 80        # reject matches far from the destination

DAY_COLORS = [
    "#0F8B8D", "#F2643D", "#3D5A80", "#E0A100", "#8E44AD",
    "#2E9E5B", "#D6336C", "#1C7ED6", "#B3541E", "#495057",
]

PERIOD_LABELS = {
    "morning": "🌅 Morning",
    "afternoon": "☀️ Afternoon",
    "evening": "🌙 Evening",
}

class GeocodingUnavailable(Exception):
    """Raised when the geocoding service cannot be reached (not cached)."""


_lock = threading.Lock()
_last_request = 0.0
_cache = None


# Geocoding cache (disk-backed so repeated demos need no API calls)

def _load_cache():
    global _cache
    if _cache is None:
        try:
            _cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _cache = {}
    return _cache


def _save_cache():
    try:
        CACHE_PATH.parent.mkdir(exist_ok=True)
        CACHE_PATH.write_text(json.dumps(_cache), encoding="utf-8")
    except OSError:
        pass


def _nominatim(query, viewbox=None):
    """Rate-limited Nominatim lookup. Returns (lat, lon) or None."""
    global _last_request

    params = {"q": query, "format": "json", "limit": 1}
    if viewbox:
        params.update({"viewbox": viewbox, "bounded": 1})

    error = None

    for attempt in range(2):        # one retry for transient timeouts
        with _lock:
            wait = MIN_INTERVAL * (attempt + 1) - (time.monotonic() - _last_request)
            if wait > 0:
                time.sleep(wait)
            try:
                response = requests.get(
                    NOMINATIM_URL, params=params, headers=HEADERS, timeout=8
                )
                response.raise_for_status()
                results = response.json()
                break
            except (requests.RequestException, ValueError) as e:
                error = e
            finally:
                _last_request = time.monotonic()
    else:
        raise GeocodingUnavailable(str(error)) from error

    if results:
        return float(results[0]["lat"]), float(results[0]["lon"])
    return None


def geocode(query, viewbox=None):
    """Cached geocode. Raises GeocodingUnavailable on network errors
    (never cached, so they can be retried later)."""
    cache = _load_cache()
    key = f"{query.lower().strip()}|{viewbox or ''}"

    if key in cache:
        return tuple(cache[key]) if cache[key] else None

    result = _nominatim(query, viewbox)

    with _lock:
        cache[key] = list(result) if result else None
        _save_cache()
    return result


def haversine_km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 6371 * 2 * math.asin(math.sqrt(h))


def _locate_place(place, destination, center):
    """Try progressively looser queries, keeping results near the destination."""
    viewbox = None
    if center:
        lat, lon = center
        viewbox = f"{lon - 0.6},{lat + 0.6},{lon + 0.6},{lat - 0.6}"

    attempts = [(f"{place}, {destination}", None)]
    if viewbox:
        attempts.append((place, viewbox))
        if "," in place:
            attempts.append((place.split(",")[0], viewbox))

    for query, box in attempts:
        coords = geocode(query, box)
        if coords and (
            not center or haversine_km(center, coords) <= MAX_DISTANCE_KM
        ):
            return coords
    return None


# Itinerary -> geocoded stops

def build_stops(travel_plan, progress=None):
    """Extract activities in visiting order and geocode them.

    Returns (center, stops, missing). Each stop has day, number, period,
    place, description and lat/lon.
    """
    destination = travel_plan["destination"]
    failures = 0                    # consecutive service failures

    try:
        center = geocode(destination)
    except GeocodingUnavailable:
        center, failures = None, 1

    activities = [
        (day["day"], period, activity)
        for day in travel_plan["itinerary"]
        for period in PERIOD_LABELS
        for activity in day[period]
    ]

    stops, missing, counters = [], [], {}

    for index, (day, period, activity) in enumerate(activities, start=1):

        try:
            coords = _locate_place(activity["place"], destination, center)
            failures = 0
        except GeocodingUnavailable:
            failures += 1
            if failures >= 3:
                raise           # service is down; let the UI report it
            coords = None

        if progress:
            progress(index / len(activities), activity["place"])

        if not coords:
            missing.append(f"Day {day}: {activity['place']}")
            continue

        counters[day] = counters.get(day, 0) + 1
        stops.append({
            "day": day,
            "number": counters[day],
            "period": period,
            "place": activity["place"],
            "description": activity["description"],
            "lat": coords[0],
            "lon": coords[1],
        })

    return center, stops, missing


def day_legs(stops):
    """Straight-line legs between consecutive stops, grouped by day."""
    legs = {}
    for day in sorted({s["day"] for s in stops}):
        day_stops = [s for s in stops if s["day"] == day]
        legs[day] = [
            {
                "from": a["place"],
                "to": b["place"],
                "km": haversine_km((a["lat"], a["lon"]), (b["lat"], b["lon"])),
            }
            for a, b in zip(day_stops, day_stops[1:])
        ]
    return legs


def day_color(day):
    return DAY_COLORS[(day - 1) % len(DAY_COLORS)]


def google_maps_url(place, destination):
    return (
        "https://www.google.com/maps/search/?api=1&query="
        + quote_plus(f"{place}, {destination}")
    )


# Folium map

def build_map(stops, destination, center, selected_day=None):

    visible = [s for s in stops if selected_day in (None, s["day"])]

    fmap = folium.Map(
        location=center or [20.6, 78.9],
        zoom_start=12 if center else 5,
        tiles=None,
        control_scale=True,
    )

    folium.TileLayer("OpenStreetMap", name="OpenStreetMap").add_to(fmap)
    Fullscreen(position="topright").add_to(fmap)

    # Softer basemap so the colored day routes stand out
    fmap.get_root().header.add_child(folium.Element(
        "<style>.leaflet-tile-pane{filter:saturate(.7) contrast(1.05)}"
        ".leaflet-popup-content-wrapper{border-radius:16px}</style>"
    ))

    for day in sorted({s["day"] for s in visible}):

        color = day_color(day)
        day_stops = [s for s in visible if s["day"] == day]
        layer = folium.FeatureGroup(name=f"Day {day}")

        # Straight-line connectors in visiting order (not road routes)
        for a, b in zip(day_stops, day_stops[1:]):
            km = haversine_km((a["lat"], a["lon"]), (b["lat"], b["lon"]))
            folium.PolyLine(
                [(a["lat"], a["lon"]), (b["lat"], b["lon"])],
                color=color, weight=4, opacity=0.85, dash_array="8 10",
                tooltip=f"Day {day}: stop {a['number']} → {b['number']} · "
                        f"{km:.1f} km straight-line",
            ).add_to(layer)

        for stop in day_stops:

            popup = f"""
            <div style="font-family:'Plus Jakarta Sans',sans-serif;width:240px">
              <div style="font:800 11px sans-serif;letter-spacing:.12em;
                          color:{color};text-transform:uppercase">
                Day {day} · Stop {stop['number']} · {PERIOD_LABELS[stop['period']]}
              </div>
              <div style="font:700 17px Georgia,serif;color:#0E2433;margin:6px 0">
                {escape(stop['place'])}
              </div>
              <div style="font-size:13px;color:#3B4B57;line-height:1.5">
                {escape(stop['description'])}
              </div>
              <a href="{escape(google_maps_url(stop['place'], destination), quote=True)}"
                 target="_blank" rel="noopener noreferrer"
                 style="display:inline-block;margin-top:10px;padding:7px 12px;
                        border-radius:10px;background:{color};color:#fff;
                        font-weight:700;font-size:12px;text-decoration:none">
                📍 Open in Google Maps
              </a>
            </div>"""

            icon = folium.DivIcon(
                icon_size=(34, 34),
                icon_anchor=(17, 17),
                html=f"""<div style="width:34px;height:34px;border-radius:50%;
                    background:{color};color:#fff;border:3px solid #fff;
                    box-shadow:0 6px 14px rgba(14,36,51,.35);display:flex;
                    align-items:center;justify-content:center;
                    font:800 14px sans-serif">{stop['number']}</div>""",
            )

            folium.Marker(
                [stop["lat"], stop["lon"]],
                icon=icon,
                tooltip=f"Day {day} · {stop['number']}. {stop['place']}",
                popup=folium.Popup(popup, max_width=280),
            ).add_to(layer)

        layer.add_to(fmap)

    folium.LayerControl(collapsed=True).add_to(fmap)

    if len(visible) > 1:
        fmap.fit_bounds(
            [[s["lat"], s["lon"]] for s in visible], padding=(40, 40)
        )
    elif visible:
        fmap.location = [visible[0]["lat"], visible[0]["lon"]]

    return fmap


if __name__ == "__main__":
    print(geocode("Hawa Mahal, Jaipur"))
    print(geocode("Hawa Mahal, Jaipur"), "(cached)")
