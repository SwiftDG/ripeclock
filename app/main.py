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


async def _fetch_forecast(params: dict) -> dict:
    """GET the forecast, trying IPv4 first.

    api.open-meteo.com publishes both A and AAAA records. httpx does not do
    Happy Eyeballs: it connects to the first address the resolver hands back
    and gives up if that fails. Plenty of container hosts, Render included,
    resolve AAAA but have no working IPv6 route, so the request dies at once
    with "Network is unreachable" while curl on the same box succeeds. Pinning
    the local address to 0.0.0.0 forces IPv4. The second attempt without it
    covers any host that is IPv6 only.
    """
    attempts = [httpx.AsyncHTTPTransport(local_address="0.0.0.0"), None]
    last: Exception | None = None
    for transport in attempts:
        try:
            async with httpx.AsyncClient(timeout=10, transport=transport) as c:
                r = await c.get(FORECAST_URL, params=params)
                r.raise_for_status()
                return r.json()
        except Exception as e:  # noqa: BLE001 - the caller decides what to do
            last = e
    raise last if last else RuntimeError("forecast failed with no error")


async def get_forecast(lat: float, lon: float) -> list[Hour]:
    """Hourly temperature and humidity for the next 4 days from Open-Meteo (free, no key)."""
    key = (round(lat, 2), round(lon, 2))
    hit = _forecast_cache.get(key)
    if hit and time.time() - hit[0] < 1800:
        return hit[1]
    params = {"latitude": lat, "longitude": lon,
              "hourly": "temperature_2m,relative_humidity_2m",
              "forecast_days": 4, "timezone": "auto"}
    payload = await _fetch_forecast(params)
    h = payload["hourly"]
    times = h.get("time") or []
    offset = int(payload.get("utc_offset_seconds", 0))
    start = _current_hour_index(times, offset)
    hours = [Hour(t, rh)
             for t, rh in zip(h["temperature_2m"][start:], h["relative_humidity_2m"][start:])
             if t is not None and rh is not None]
    if not hours:
        raise ValueError("forecast had no usable hours")
    _forecast_cache[key] = (time.time(), hours)
    return hours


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
            hours, source = await get_forecast(p.lat, p.lon), "live"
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
    t0 = time.time()
    try:
        hours = await get_forecast(6.5244, 3.3792)
        out["ok"] = True
        out["hours"] = len(hours)
        out["first_hour"] = {"temp_c": hours[0].temp_c, "rh_pct": hours[0].rh_pct}
    except Exception as e:
        out["ok"] = False
        out["error_type"] = type(e).__name__
        out["error"] = str(e)[:400]
    out["seconds"] = round(time.time() - t0, 2)
    return out
