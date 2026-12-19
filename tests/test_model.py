import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app.model import Hour, plan_basket, advise, wet_bulb_stull, stage_from_hue_stats, felt_temperature

def lagos_day(n_hours=96):
    # rough Lagos dry-season pattern: 25 C night, 33 C afternoon, RH 60-85 %
    import math
    out = []
    for i in range(n_hours):
        h = i % 24
        t = 29 + 4 * math.sin((h - 9) / 24 * 2 * math.pi)
        rh = 72 - 12 * math.sin((h - 9) / 24 * 2 * math.pi)
        out.append(Hour(t, rh))
    return out

def test_wet_bulb_known_value():
    # Stull's paper: 20 C, 50 % RH -> about 13.7 C
    assert abs(wet_bulb_stull(20, 50) - 13.7) < 0.3

def test_cooler_is_colder_than_shade_and_sun():
    assert felt_temperature("cooler", 32, 60) < felt_temperature("shade", 32, 60) < felt_temperature("sun", 32, 60)

def test_options_ordered():
    p = plan_basket("red", lagos_day())
    h = {o.option: o.hours_left for o in p.options}
    assert h["sun"] < h["shade"] < h["cooler"]

def test_greener_lasts_longer():
    a = plan_basket("pink", lagos_day()).options[1].hours_left
    b = plan_basket("red", lagos_day()).options[1].hours_left
    assert a > b

def test_advice_prefers_cooler_when_sun_loses_stock():
    p = plan_basket("red", lagos_day())
    adv = advise(p, baskets=4, kg_per_basket=25, price_per_basket=40000, hours_to_sell=120)
    assert adv.expected_kg_lost["cooler"] <= adv.expected_kg_lost["sun"]

def test_stage_mapping():
    assert stage_from_hue_stats(0.95, 0.03, 0.02) == "red"
    assert stage_from_hue_stats(0.02, 0.03, 0.9) == "green"
    assert stage_from_hue_stats(0.5, 0.2, 0.3) == "light_red"
