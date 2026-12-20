import datetime as dt
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient

from app import main as m
from app.model import Hour, plan_basket, advise


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "LOG_PATH", tmp_path / "impact.jsonl")
    m._forecast_cache.clear()
    return TestClient(m.app)


# --- current hour lookup ---------------------------------------------------

def test_current_hour_index_picks_the_hour_we_are_in():
    offset = 3600  # UTC+1, Lagos
    now_local = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=offset)
    midnight = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    times = [(midnight + dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:00") for i in range(96)]
    assert m._current_hour_index(times, offset) == now_local.hour


def test_current_hour_index_handles_a_list_that_starts_later():
    offset = 0
    times = ["2099-01-01T00:00", "2099-01-01T01:00"]
    assert m._current_hour_index(times, offset) == 0  # all in the future, start at the top


def test_current_hour_index_survives_an_empty_list():
    assert m._current_hour_index([], 3600) == 0


# --- offline path ----------------------------------------------------------

def test_manual_reading_skips_the_network(client, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("should not call the weather service")
    monkeypatch.setattr(m, "get_forecast", boom)
    r = client.post("/api/plan", json={"stage": "red", "manual_temp_c": 33, "manual_rh_pct": 70,
                                       "baskets": 4, "kg_per_basket": 25, "hours_to_sell": 96})
    assert r.status_code == 200
    body = r.json()
    assert body["forecast_source"] == "manual"
    assert body["now"]["temp_c"] == 33
    assert len(body["options"]) == 3


def test_weather_failure_returns_503_and_says_what_to_do(client, monkeypatch):
    async def fail(*a, **k):
        raise RuntimeError("connection refused")
    monkeypatch.setattr(m, "get_forecast", fail)
    r = client.post("/api/plan", json={"stage": "red"})
    assert r.status_code == 503
    detail = r.json()["detail"]
    assert detail["error"] == "no_forecast"
    assert "temperature" in detail["message"]


def test_unknown_stage_is_rejected(client):
    assert client.post("/api/plan", json={"stage": "banana"}).status_code == 400


def test_empty_price_still_produces_a_plan(client):
    r = client.post("/api/plan", json={"stage": "red", "manual_temp_c": 31,
                                       "price_per_basket": 0, "hours_to_sell": 200})
    assert r.status_code == 200
    assert all(v == 0 for v in r.json()["advice"]["expected_naira_lost"].values())


# --- impact log ------------------------------------------------------------

def test_impact_totals_and_skips_a_corrupt_line(client):
    client.post("/api/log", json={"stage": "red", "option_chosen": "cooler",
                                  "kg_saved": 10, "naira_saved": 5000})
    with m.LOG_PATH.open("a") as f:
        f.write("{not json\n\n")
    client.post("/api/log", json={"stage": "pink", "option_chosen": "shade",
                                  "kg_saved": 2.5, "naira_saved": 500})
    body = client.get("/api/impact").json()
    assert body == {"actions": 2, "kg_saved": 12.5, "naira_saved": 5500}


def test_vision_is_off_without_a_key(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert client.post("/api/vision", json={"image_b64": "x"}).json() == {"available": False}


# --- decision layer --------------------------------------------------------

def hot(n=96):
    return [Hour(34, 70) for _ in range(n)]


def mild(n=96):
    return [Hour(22, 70) for _ in range(n)]


def test_when_nothing_spoils_it_recommends_the_easiest_option():
    adv = advise(plan_basket("green", mild()), baskets=1, kg_per_basket=25,
                 price_per_basket=0, hours_to_sell=24)
    assert adv.expected_kg_lost["sun"] == 0
    assert adv.best_option == "sun"          # do not haul baskets for nothing
    assert "No rush" in adv.headline


def test_it_picks_the_cheaper_of_two_equally_good_options():
    plan = plan_basket("red", mild())
    adv = advise(plan, baskets=1, kg_per_basket=25, price_per_basket=0, hours_to_sell=1000)
    losses = adv.expected_kg_lost
    # shade and cooler both beat sun here; the recommendation must not be sun
    assert losses[adv.best_option] == min(losses.values())
    assert adv.best_option != "sun"


def test_hopeless_stock_is_sent_to_a_processor():
    adv = advise(plan_basket("overripe", hot()), baskets=4, kg_per_basket=25,
                 price_per_basket=40000, hours_to_sell=96)
    assert adv.sell_to_processor
    assert "processor" in adv.headline


# --- forecast sources ------------------------------------------------------

import datetime as _dt


def _metno_payload(n_hourly=4, n_sixhourly=2):
    base = _dt.datetime.now(_dt.timezone.utc).replace(minute=0, second=0, microsecond=0)
    ts = []
    for i in range(n_hourly):
        ts.append({"time": (base + _dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:00:00Z"),
                   "data": {"instant": {"details": {"air_temperature": 30.0 + i,
                                                    "relative_humidity": 70}}}})
    for j in range(n_sixhourly):
        at = base + _dt.timedelta(hours=n_hourly - 1 + 6 * (j + 1))
        ts.append({"time": at.strftime("%Y-%m-%dT%H:00:00Z"),
                   "data": {"instant": {"details": {"air_temperature": 25.0,
                                                    "relative_humidity": 90}}}})
    return {"properties": {"timeseries": ts}}


def test_met_no_holds_each_point_for_the_gap_it_covers(monkeypatch):
    """Six-hourly entries must not be squeezed into one hour each."""
    import asyncio

    async def fake(url, params):
        return _metno_payload()
    monkeypatch.setattr(m, "_get_json", fake)
    hours = asyncio.run(m._from_met_no(6.5, 3.4))
    # 3 one-hour gaps, then one entry covering 6 hours, then a 6-hour entry,
    # then the last point held for one hour
    assert len(hours) == 3 + 6 + 6 + 1
    assert hours[0].temp_c == 30.0
    assert hours[-1].temp_c == 25.0


def test_forecast_falls_back_to_met_no(monkeypatch):
    import asyncio
    m._forecast_cache.clear()
    calls = []

    async def om_fails(lat, lon):
        calls.append("open_meteo")
        raise RuntimeError("429 Too Many Requests")

    async def metno_works(lat, lon):
        calls.append("met_no")
        return [Hour(31, 70)] * 48

    monkeypatch.setattr(m, "_from_open_meteo", om_fails)
    monkeypatch.setattr(m, "_from_met_no", metno_works)
    hours, source = asyncio.run(m.get_forecast(6.5, 3.4))
    assert calls == ["open_meteo", "met_no"]
    assert source == "live_backup" and len(hours) == 48


def test_forecast_serves_a_stale_cache_when_every_source_fails(monkeypatch):
    import asyncio
    import time as _time
    m._forecast_cache.clear()
    # a cache entry older than the 30 minute freshness window
    m._forecast_cache[(6.5, 3.4)] = (_time.time() - 7200, [Hour(29, 75)] * 24)

    async def boom(lat, lon):
        raise RuntimeError("down")
    monkeypatch.setattr(m, "_from_open_meteo", boom)
    monkeypatch.setattr(m, "_from_met_no", boom)
    hours, source = asyncio.run(m.get_forecast(6.5, 3.4))
    assert source == "cached" and len(hours) == 24
    m._forecast_cache.clear()


def test_forecast_raises_when_everything_fails_and_nothing_is_cached(monkeypatch):
    import asyncio
    m._forecast_cache.clear()

    async def boom(lat, lon):
        raise RuntimeError("down")
    monkeypatch.setattr(m, "_from_open_meteo", boom)
    monkeypatch.setattr(m, "_from_met_no", boom)
    with pytest.raises(RuntimeError):
        asyncio.run(m.get_forecast(6.5, 3.4))


def test_a_cached_forecast_is_labelled_for_the_trader(client, monkeypatch):
    import time as _time
    m._forecast_cache.clear()
    m._forecast_cache[(6.52, 3.38)] = (_time.time() - 7200, [Hour(29, 75)] * 48)

    async def boom(lat, lon):
        raise RuntimeError("down")
    monkeypatch.setattr(m, "_from_open_meteo", boom)
    monkeypatch.setattr(m, "_from_met_no", boom)
    body = client.post("/api/plan", json={"stage": "red"}).json()
    assert body["forecast_source"] == "cached"
    m._forecast_cache.clear()


def test_diag_reports_each_source_separately(client, monkeypatch):
    async def om_fails(lat, lon):
        raise RuntimeError("429 Too Many Requests")

    async def metno_works(lat, lon):
        return [Hour(31, 70)] * 48
    monkeypatch.setattr(m, "_from_open_meteo", om_fails)
    monkeypatch.setattr(m, "_from_met_no", metno_works)
    body = client.get("/api/diag").json()
    assert body["ok"] is True
    assert body["sources"]["open_meteo"]["ok"] is False
    assert "429" in body["sources"]["open_meteo"]["error"]
    assert body["sources"]["met_no"]["ok"] is True
