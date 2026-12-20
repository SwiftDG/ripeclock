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


# --- outbound transport ----------------------------------------------------

def test_forecast_falls_back_to_the_default_transport(monkeypatch):
    """IPv4 is tried first; if that route is dead the plain client still runs."""
    import asyncio
    seen = []

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"ok": True}

    class FakeClient:
        def __init__(self, *a, transport=None, **k):
            self.transport = transport

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, params=None):
            seen.append(self.transport)
            if self.transport is not None:          # the IPv4-pinned attempt
                raise OSError("Network is unreachable")
            return FakeResponse()

    monkeypatch.setattr(m.httpx, "AsyncClient", FakeClient)
    assert asyncio.run(m._fetch_forecast({})) == {"ok": True}
    assert len(seen) == 2 and seen[0] is not None and seen[1] is None


def test_forecast_raises_when_both_attempts_fail(monkeypatch):
    import asyncio

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, params=None):
            raise OSError("Network is unreachable")

    monkeypatch.setattr(m.httpx, "AsyncClient", FakeClient)
    with pytest.raises(OSError):
        asyncio.run(m._fetch_forecast({}))


def test_diag_reports_a_failure_instead_of_crashing(client, monkeypatch):
    async def fail(*a, **k):
        raise RuntimeError("Network is unreachable")
    monkeypatch.setattr(m, "get_forecast", fail)
    body = client.get("/api/diag").json()
    assert body["ok"] is False
    assert body["error_type"] == "RuntimeError"
    assert "unreachable" in body["error"]
