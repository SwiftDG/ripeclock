"""RipeClock API: FastAPI app that also serves the web page."""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import time
from dataclasses import asdict

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .model import (Hour, STAGE_LIFE_DAYS, STAGE_LABEL, OPTION_TEXT, advise,
                    flat_forecast, plan_basket)

ROOT = pathlib.Path(__file__).resolve().parents[1]
app = FastAPI(title="RipeClock")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

LOG_PATH = pathlib.Path(os.getenv("RIPECLOCK_LOG", ROOT / "impact_log.jsonl"))
FORECAST_URL = os.getenv("RIPECLOCK_FORECAST_URL", "https://api.open-meteo.com/v1/forecast")
MET_NO_URL = os.getenv("RIPECLOCK_METNO_URL",
                       "https://api.met.no/weatherapi/locationforecast/2.0/compact")
_forecast_cache: dict[tuple, tuple[float, list[Hour]]] = {}


def _current_hour_index(times: list[str], utc_offset_s: int) -> int:
    """Index of the hour we are in now, inside Open-Meteo's local time array.

    Open-Meteo returns local wall-clock stamps like "2026-12-19T14:00" with a
    separate utc_offset_seconds. Working the index out from those two is right
    at any longitude. The previous version added a fixed hour for Lagos, which
    was wrong for every other place and wrong for one hour each night.
    """
    if not times:
        return 0
    now_local = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=utc_offset_s)
    stamp = now_local.strftime("%Y-%m-%dT%H:00")
    try:
        return times.index(stamp)
    except ValueError:
        # Fall back to the first hour at or after now, else the start.
        for i, t in enumerate(times):
            if t >= stamp:
                return i
        return 0


USER_AGENT = os.getenv(
    "RIPECLOCK_USER_AGENT",
    "RipeClock/1.0 (https://github.com/SwiftDG/ripeclock)")


async def _get_json(url: str, params: dict) -> dict:
    async with httpx.AsyncClient(timeout=12, headers={"User-Agent": USER_AGENT}) as c:
        r = await c.get(url, params=params)
        r.raise_for_status()
        return r.json()


async def _from_open_meteo(lat: float, lon: float) -> list[Hour]:
    payload = await _get_json(FORECAST_URL, {
        "latitude": lat, "longitude": lon,
        "hourly": "temperature_2m,relative_humidity_2m",
        "forecast_days": 4, "timezone": "auto"})
    h = payload["hourly"]
    start = _current_hour_index(h.get("time") or [],
                                int(payload.get("utc_offset_seconds", 0)))
    return [Hour(t, rh)
            for t, rh in zip(h["temperature_2m"][start:], h["relative_humidity_2m"][start:])
            if t is not None and rh is not None]


async def _from_met_no(lat: float, lon: float) -> list[Hour]:
    """Backup forecast from the Norwegian Meteorological Institute.

    Open-Meteo's free tier limits by IP address, and a shared host such as a
    free Render instance can already be over that limit through no fault of
    ours: the deployed app got 429 on its first ever call. met.no is free,
    needs no key, and asks only for a User-Agent that identifies the caller.
    Its timestamps are UTC, and it drops to six-hourly after about three
    days, which is past the window this model needs.
    """
    payload = await _get_json(MET_NO_URL, {"lat": round(lat, 4), "lon": round(lon, 4)})
    now = dt.datetime.now(dt.timezone.utc)
    points: list[tuple[dt.datetime, float, float]] = []
    for entry in payload["properties"]["timeseries"]:
        when = dt.datetime.fromisoformat(entry["time"].replace("Z", "+00:00"))
        if when < now - dt.timedelta(hours=1):
            continue
        d = entry["data"]["instant"]["details"]
        t, rh = d.get("air_temperature"), d.get("relative_humidity")
        if t is not None and rh is not None:
            points.append((when, float(t), float(rh)))

    # met.no is hourly for about two and a half days and six-hourly after
    # that. Taking one Hour per entry would quietly squeeze six hours into
    # one and make the stock look longer-lived than it is, so each point is
    # held for the gap until the next one.
    hours: list[Hour] = []
    for i, (when, t, rh) in enumerate(points):
        if i + 1 < len(points):
            span = round((points[i + 1][0] - when).total_seconds() / 3600)
        else:
            span = 1
        hours.extend([Hour(t, rh)] * max(1, min(12, span)))
        if len(hours) >= 96:
            break
    return hours[:96]


async def get_forecast(lat: float, lon: float) -> tuple[list[Hour], str]:
    """Hourly temperature and humidity, with a backup source and a stale cache.

    Returns the hours and where they came from. Open-Meteo first, met.no if
    that fails, and failing both, whatever we last managed to fetch for this
    place rather than nothing at all. Only when there is no cache either does
    this raise, and the app then asks the trader for a reading.
    """
    key = (round(lat, 2), round(lon, 2))
    hit = _forecast_cache.get(key)
    if hit and time.time() - hit[0] < 1800:
        return hit[1], "live"

    errors = []
    for source, fetch in (("live", _from_open_meteo), ("live_backup", _from_met_no)):
        try:
            hours = await fetch(lat, lon)
            if not hours:
                raise ValueError("no usable hours in the response")
            _forecast_cache[key] = (time.time(), hours)
            return hours, source
        except Exception as e:  # noqa: BLE001 - try the next source
            errors.append(f"{source}: {type(e).__name__}: {str(e)[:120]}")

    if hit:
        return hit[1], "cached"
    raise RuntimeError("; ".join(errors))


DEMO_PATH = pathlib.Path(__file__).resolve().parent / "demo_forecast.json"
_demo_cache: list[Hour] | None = None


def demo_forecast() -> list[Hour]:
    """Replay a real Open-Meteo response recorded for Lagos.

    Demo mode has to give the same answer on every take of the screen
    recording, and has to work when the venue wifi does not. These are real
    recorded numbers, not invented ones, and the page says so on screen.
    """
    global _demo_cache
    if _demo_cache is None:
        d = json.loads(DEMO_PATH.read_text())
        start = int(d.get("start_hour_index", 0))
        _demo_cache = [Hour(t, rh) for t, rh in
                       zip(d["temperature_2m"][start:], d["relative_humidity_2m"][start:])
                       if t is not None and rh is not None]
    return _demo_cache


class PlanIn(BaseModel):
    stage: str
    lat: float = 6.5244   # Lagos default
    lon: float = 3.3792
    baskets: float = Field(1, gt=0)
    kg_per_basket: float = Field(25, gt=0)
    price_per_basket: float = Field(0, ge=0)
    hours_to_sell: float = Field(48, ge=0)
    life_fraction_left: float = Field(1.0, ge=0, le=1)
    # Offline path: a reading the trader took themselves. When these are set we
    # skip the network entirely and hold the reading steady.
    manual_temp_c: float | None = Field(None, ge=-20, le=60)
    manual_rh_pct: float | None = Field(None, ge=1, le=100)
    # Demo mode replays a forecast recorded from Open-Meteo, so a screen
    # recording shows the same numbers every take and needs no network.
    demo: bool = False


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/api/stages")
def stages():
    return [{"id": k, "label": STAGE_LABEL[k], "days_at_25C": v} for k, v in STAGE_LIFE_DAYS.items()]


@app.post("/api/plan")
async def make_plan(p: PlanIn):
    if p.stage not in STAGE_LIFE_DAYS:
        raise HTTPException(400, "unknown stage")

    if p.demo:
        hours, source = demo_forecast(), "demo"
    elif p.manual_temp_c is not None:
        rh = p.manual_rh_pct if p.manual_rh_pct is not None else 70.0
        hours, source = flat_forecast(p.manual_temp_c, rh), "manual"
    else:
        try:
            hours, source = await get_forecast(p.lat, p.lon)
        except Exception as e:
            raise HTTPException(
                503,
                {"error": "no_forecast",
                 "message": "Could not reach the weather service. "
                            "Type today's temperature and RipeClock will work offline.",
                 "detail": str(e)[:200]})

    plan = plan_basket(p.stage, hours, p.life_fraction_left)
    adv = advise(plan, p.baskets, p.kg_per_basket, p.price_per_basket, p.hours_to_sell)
    now = hours[0]
    return {
        "stage": plan.stage, "stage_label": plan.stage_label,
        "forecast_source": source,
        "now": {"temp_c": now.temp_c, "rh_pct": now.rh_pct},
        "forecast": [asdict(h) for h in hours[:72]],
        "options": [{**asdict(o), "text": OPTION_TEXT[o.option]} for o in plan.options],
        "advice": asdict(adv),
    }


class LogIn(BaseModel):
    stage: str
    option_chosen: str
    kg_saved: float = Field(ge=0)
    naira_saved: float = Field(ge=0)


@app.post("/api/log")
def log_action(entry: LogIn):
    rec = {"ts": int(time.time()), **entry.model_dump()}
    with LOG_PATH.open("a") as f:
        f.write(json.dumps(rec) + "\n")
    return {"ok": True}


@app.get("/api/impact")
def impact():
    kg = naira = 0.0
    n = 0
    if LOG_PATH.exists():
        for line in LOG_PATH.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
                kg += float(r["kg_saved"])
                naira += float(r["naira_saved"])
                n += 1
            except (ValueError, KeyError, TypeError):
                continue  # skip a truncated or hand-edited line rather than 500
    return {"actions": n, "kg_saved": round(kg, 1), "naira_saved": round(naira)}


class PhotoIn(BaseModel):
    image_b64: str  # JPEG, base64 without the data: prefix


@app.post("/api/vision")
async def vision_check(p: PhotoIn):
    """Optional second opinion from Gemini on bruises, mould and soft spots.

    Only runs if GEMINI_API_KEY is set. The colour stage itself is computed in
    the browser and works offline.
    """
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return {"available": False}
    prompt = ("You are checking a basket of tomatoes for a market trader. "
              "Reply with JSON only: {\"damaged_fraction\": number 0-1, "
              "\"issues\": [short strings], \"comment\": one short sentence}. "
              "Count bruised, split, mouldy or very soft-looking fruit as damaged.")
    body = {"contents": [{"parts": [{"text": prompt},
                                    {"inline_data": {"mime_type": "image/jpeg", "data": p.image_b64}}]}],
            "generationConfig": {"response_mime_type": "application/json"}}
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(url, json=body)
            r.raise_for_status()
            text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        data = json.loads(text)
        frac = float(data.get("damaged_fraction", 0))
        return {"available": True,
                "damaged_fraction": max(0.0, min(1.0, frac)),
                "issues": data.get("issues", []),
                "comment": data.get("comment", "")}
    except Exception as e:
        return {"available": False, "error": str(e)[:200]}


@app.get("/api/diag")
async def diag():
    """Is the weather service reachable from wherever this is deployed?

    The plan endpoint hides the underlying error behind a message written for
    a trader, which is right for them and useless for debugging a deployment.
    This reports what actually happened.
    """
    import socket
    out: dict = {"forecast_url": FORECAST_URL}
    try:
        infos = socket.getaddrinfo("api.open-meteo.com", 443, proto=socket.IPPROTO_TCP)
        out["resolves_to"] = sorted({i[4][0] for i in infos})
    except Exception as e:
        out["resolves_to"] = f"lookup failed: {e}"
    out["sources"] = {}
    for name, fetch in (("open_meteo", _from_open_meteo), ("met_no", _from_met_no)):
        t0 = time.time()
        try:
            hours = await fetch(6.5244, 3.3792)
            out["sources"][name] = {
                "ok": True, "hours": len(hours),
                "first_hour": {"temp_c": hours[0].temp_c, "rh_pct": hours[0].rh_pct},
                "seconds": round(time.time() - t0, 2)}
        except Exception as e:
            out["sources"][name] = {
                "ok": False, "error_type": type(e).__name__,
                "error": str(e)[:300], "seconds": round(time.time() - t0, 2)}
    out["ok"] = any(v["ok"] for v in out["sources"].values())
    return out
