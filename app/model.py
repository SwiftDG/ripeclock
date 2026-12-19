"""RipeClock core model.

Turns (ripeness stage, hourly temperature and humidity forecast, storage option)
into "hours until this basket is no longer sellable as fresh".

Approach
--------
Ripening and decay are temperature-driven rate processes. We use the Q10 rule
used across postharvest science: the rate multiplies by Q10 for every 10 C rise.

    k(T) = k_ref * Q10 ** ((T - T_ref) / 10)

Each stage starts with a "remaining life" in days at the reference temperature.
Every forecast hour uses up 1/24 day * k(T)/k_ref of that budget. When the
budget reaches zero, the basket is past fresh sale.

Storage options change the temperature the tomatoes actually feel:
  * open sun (market default): air temperature + a sun-load penalty
  * shade with airflow: air temperature
  * evaporative clay-pot cooler (ZECC): the air is cooled toward the wet-bulb
    temperature. Cooler outlet T = T_db - eff * (T_db - T_wb).

All constants below are first estimates taken from published ranges and are
meant to be calibrated against real baskets. They are listed in one place so
they can be replaced.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable

# --- constants (estimates; see README "Assumptions") -----------------------
T_REF_C = 25.0          # reference temperature for the life budget
Q10 = 2.5               # typical range for fresh produce is 2 to 3
SUN_PENALTY_C = 4.0     # extra heat on fruit sitting in direct sun (estimate)
ZECC_EFFICIENCY = 0.6   # fraction of the wet-bulb depression a clay-pot cooler achieves
MIN_TEMP_C = 10.0       # below ~10 C tomatoes get chilling injury; we floor the model here

# Remaining fresh-sale life at 25 C, in days, by USDA colour stage.
# "One week on the counter" for ripe tomatoes is the anchor for the red stage.
STAGE_LIFE_DAYS = {
    "green": 14.0,
    "breaker": 11.0,
    "turning": 9.0,
    "pink": 8.0,
    "light_red": 7.5,
    "red": 7.0,
    "overripe": 1.5,
}
STAGE_LABEL = {
    "green": "Mature green",
    "breaker": "Breaker",
    "turning": "Turning",
    "pink": "Pink",
    "light_red": "Light red",
    "red": "Red ripe",
    "overripe": "Overripe, soft spots",
}


def wet_bulb_stull(t_c: float, rh_pct: float) -> float:
    """Wet-bulb temperature (C) from dry-bulb and RH using Stull (2011).

    Valid for RH 5-99 % and T -20 to 50 C at sea-level pressure, accurate to
    about +/-1 C, which is fine for this purpose.
    """
    rh = max(5.0, min(99.0, rh_pct))
    return (
        t_c * math.atan(0.151977 * math.sqrt(rh + 8.313659))
        + math.atan(t_c + rh)
        - math.atan(rh - 1.676331)
        + 0.00391838 * rh ** 1.5 * math.atan(0.023101 * rh)
        - 4.686035
    )


def felt_temperature(option: str, t_air: float, rh: float) -> float:
    if option == "sun":
        t = t_air + SUN_PENALTY_C
    elif option == "shade":
        t = t_air
    elif option == "cooler":
        t = t_air - ZECC_EFFICIENCY * (t_air - wet_bulb_stull(t_air, rh))
    else:
        raise ValueError(f"unknown option {option}")
    return max(MIN_TEMP_C, t)


def rate_factor(t_c: float) -> float:
    return Q10 ** ((t_c - T_REF_C) / 10.0)


@dataclass
class Hour:
    temp_c: float
    rh_pct: float


@dataclass
class OptionResult:
    option: str
    hours_left: float
    avg_felt_temp_c: float
    capped: bool = False  # True if the forecast ran out before the budget did


@dataclass
class Plan:
    stage: str
    stage_label: str
    options: list[OptionResult] = field(default_factory=list)


def hours_until_unsellable(stage: str, hours: list[Hour], option: str,
                           life_fraction_left: float = 1.0) -> OptionResult:
    """Walk through the forecast hour by hour, spending the life budget."""
    if stage not in STAGE_LIFE_DAYS:
        raise ValueError(f"unknown stage {stage}")
    budget = STAGE_LIFE_DAYS[stage] * 24.0 * max(0.0, min(1.0, life_fraction_left))
    used, n, temps = 0.0, 0, []
    for h in hours:
        ft = felt_temperature(option, h.temp_c, h.rh_pct)
        temps.append(ft)
        step = rate_factor(ft)
        if used + step >= budget:
            frac = (budget - used) / step
            return OptionResult(option, n + frac, sum(temps) / len(temps))
        used += step
        n += 1
    # Forecast ran out: extend with the last 24 h average conditions.
    tail = hours[-24:] if len(hours) >= 24 else hours
    avg_step = sum(rate_factor(felt_temperature(option, h.temp_c, h.rh_pct)) for h in tail) / len(tail)
    extra = (budget - used) / avg_step
    return OptionResult(option, n + extra, sum(temps) / len(temps), capped=True)


def plan_basket(stage: str, hours: Iterable[Hour], life_fraction_left: float = 1.0) -> Plan:
    hrs = list(hours)
    if not hrs:
        raise ValueError("no forecast hours")
    plan = Plan(stage, STAGE_LABEL[stage])
    for opt in ("sun", "shade", "cooler"):
        plan.options.append(hours_until_unsellable(stage, hrs, opt, life_fraction_left))
    return plan


def stage_from_hue_stats(red_frac: float, orange_frac: float, green_frac: float,
                         dark_spot_frac: float = 0.0) -> str:
    """Map colour fractions of the tomato pixels to a USDA-style colour stage.

    The USDA tomato colour classes are defined by the share of the surface that
    is red/pink versus green. We use the same idea on the photo's tomato pixels.
    """
    if dark_spot_frac > 0.08:
        return "overripe"
    reddish = red_frac + 0.5 * orange_frac
    if reddish < 0.10 and green_frac > 0.6:
        return "green"
    if reddish < 0.10:
        return "breaker"
    if reddish < 0.30:
        return "turning"
    if reddish < 0.60:
        return "pink"
    if reddish < 0.90:
        return "light_red"
    return "red"


# --- decision layer --------------------------------------------------------
OPTION_TEXT = {
    "sun": "Leave it as it is (open sun)",
    "shade": "Move it into shade with airflow",
    "cooler": "Put it in a clay-pot (evaporative) cooler",
}

# How much work each option costs the trader. When two options save the same
# amount of stock we recommend the easier one: there is no point carrying
# baskets to a cooler that saves nothing.
OPTION_EFFORT = {"sun": 0, "shade": 1, "cooler": 2}


@dataclass
class Advice:
    best_option: str
    headline: str
    expected_kg_lost: dict
    expected_naira_lost: dict
    sell_to_processor: bool


def advise(plan: Plan, baskets: float, kg_per_basket: float, price_per_basket: float,
           hours_to_sell: float) -> Advice:
    """Compare options by how much of the stock would spoil before it is sold.

    Simple model: sales happen at a steady rate over `hours_to_sell`. Anything
    still unsold when the basket runs out of life counts as lost fresh value.
    """
    kg_total = baskets * kg_per_basket
    kg_lost, naira_lost = {}, {}
    for r in plan.options:
        if hours_to_sell <= 0 or r.hours_left >= hours_to_sell:
            frac = 0.0
        else:
            frac = 1.0 - r.hours_left / hours_to_sell
        kg_lost[r.option] = round(kg_total * frac, 1)
        naira_lost[r.option] = round(baskets * price_per_basket * frac)
    by_option = {r.option: r for r in plan.options}
    best = min(plan.options,
               key=lambda r: (kg_lost[r.option], OPTION_EFFORT[r.option])).option
    best_hours = by_option[best].hours_left
    processor = kg_lost[best] > 0.25 * kg_total
    if processor:
        headline = (f"Even the best option gives about {best_hours:.0f} hours, and you need "
                    f"{hours_to_sell:.0f}. Sell part of this stock now to a processor or dryer.")
    elif kg_lost["sun"] == 0:
        headline = (f"No rush. About {by_option['sun'].hours_left:.0f} hours of fresh life left "
                    "even in the open sun.")
    else:
        headline = (f"{OPTION_TEXT[best]}. That buys about {best_hours:.0f} hours and keeps "
                    f"about {kg_lost['sun'] - kg_lost[best]:.0f} kg sellable.")
    return Advice(best, headline, kg_lost, naira_lost, processor)


def flat_forecast(temp_c: float, rh_pct: float, n_hours: int = 96) -> list[Hour]:
    """A forecast built from one reading the trader took themselves.

    Used when there is no internet and Open-Meteo cannot be reached. We hold
    the reading steady instead of inventing a day and night curve, because we
    do not know how the weather will move. Holding a daytime reading flat is
    the pessimistic choice, which is the safe direction for someone deciding
    whether to sell now.
    """
    return [Hour(float(temp_c), float(rh_pct)) for _ in range(max(1, int(n_hours)))]
