from functools import lru_cache
from threading import Lock
import time
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
import httpx

import config
from database import get_db
from .content import coordinates, trip_phase, waypoints
from .security import allowed
from .web import ROOT, entry_for, member_for

router = APIRouter()
_route_lock = Lock()
_last_route_request = 0.0


@lru_cache(maxsize=256)
def road_geometry(points, mode, hour):
    base = config.env("LANKA_ROUTING_URL", "https://routing.openstreetmap.de/routed-{mode}")
    if not base:
        raise ValueError
    base = base.format(mode=mode).rstrip("/")
    query = ";".join(f"{lng:.6f},{lat:.6f}" for lat, lng in points)
    global _last_route_request
    with _route_lock:
        time.sleep(max(0, _last_route_request + 1 - time.monotonic()))
        _last_route_request = time.monotonic()
        with httpx.Client(timeout=httpx.Timeout(8, connect=5), headers={"User-Agent": "Nuvora-Lanka/1.0 (+https://nvra.pro)"}) as client:
            response = client.get(f"{base}/route/v1/{'foot' if mode == 'foot' else 'driving'}/{query}", params={
                "overview": "full", "geometries": "geojson", "alternatives": "false", "steps": "false",
            })
            response.raise_for_status()
            route = response.json()["routes"][0]
    return {"geometry": route["geometry"], "distance": route["distance"], "duration": route["duration"]}


@router.get(ROOT + "/api/route/{entry_id}")
def route_geometry(request: Request, entry_id: int, back: bool = False, db=Depends(get_db)):
    member = member_for(request, db, "map", api=True)
    if member.child:
        # Children may see map geometry, but never transfer contacts.
        from .models import Entry
        row = db.get(Entry, entry_id)
        if not row or row.kind != "transport" or not row.published or row.family_id not in {None, member.family_id}:
            raise HTTPException(404)
    else:
        row = entry_for(db, member, entry_id, "transport")
    try:
        if back and row.data.get("return", "").lower() not in {"да", "true", "1", "yes", "on"}:
            raise HTTPException(404)
        points = tuple(waypoints(row.data.get("waypoints")))
        if not points or row.status == "cancelled":
            raise HTTPException(404)
        mode = "foot" if row.data.get("profile") == "foot" else "car"
        return road_geometry(points[::-1] if back else points, mode, int(time.time()) // 3600)
    except (httpx.HTTPError, ImportError, ValueError, IndexError, KeyError):
        return JSONResponse({"error": "Сервис маршрутов временно недоступен."}, status_code=503)


@lru_cache(maxsize=64)
def forecast(lat, lon, day, hour):
    query = urlencode({"latitude": lat, "longitude": lon, "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunset",
                       "timezone": "Asia/Colombo", "start_date": day, "end_date": day})
    base = config.env("LANKA_WEATHER_URL", "https://api.open-meteo.com/v1/forecast").rstrip("/")
    response = httpx.get(f"{base}?{query}", timeout=4)
    response.raise_for_status()
    daily = response.json()["daily"]
    return {key: daily[key][0] for key in ("temperature_2m_max", "temperature_2m_min", "precipitation_probability_max", "sunset")}


@router.get(ROOT + "/api/weather")
def weather(request: Request, db=Depends(get_db)):
    member = member_for(request, db, api=True)
    state = trip_phase(db, member)
    try:
        row = state["today_rows"][0] if state.get("today_rows") else state.get("next_row")
        if not row or not allowed(member, "route") or not 0 <= (row.day - state["today"]).days <= 15:
            raise HTTPException(404)
        if not row.data.get("lat") or not row.data.get("lon"):
            raise HTTPException(404)
        lat, lon = coordinates(row.data["lat"], row.data["lon"])
        return {**forecast(round(lat, 2), round(lon, 2), row.day.isoformat(), int(time.time()) // 3600),
                "day": row.day.strftime("%d.%m")}
    except (httpx.HTTPError, ImportError, ValueError, KeyError, IndexError):
        return JSONResponse({"error": "Прогноз сейчас недоступен."}, status_code=503)
