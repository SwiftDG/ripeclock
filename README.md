# RipeClock

**A sell-by clock for tomato traders who have no cold room.**

Take a photo of a basket. RipeClock reads how ripe the tomatoes are from their colour, pulls the live temperature and humidity forecast for where you are, and tells you how many hours of fresh sale the basket has left. It then compares three things you can actually do today:

1. leave it as it is in the open sun,
2. move it into shade with airflow,
3. put it in a clay-pot evaporative cooler (a Zero Energy Cooling Chamber),

and shows how many kilograms, and how much money, each choice saves before you can sell it all. Every action you take is logged as kilograms of food kept out of the bin.

Built for Arbiter Hacks V1, Theme Track: Rethinking Waste.

**Live app:** https://ripeclock.onrender.com

| Start | Reading the fruit | The decision |
|---|---|---|
| ![Start screen](docs/01-start.png) | ![Ripeness read from the photo](docs/02-reading.png) | ![Best action and what each option costs](docs/03-decision.png) |

## Why

Nigeria loses a large share of its tomatoes between harvest and the plate. PwC estimated that about 45% of fresh tomatoes produced in 2017 were lost, and a Feed the Future policy brief puts losses at over half of the 1.8 million tonnes produced, with ripe tomatoes lasting about a week on the counter. A field study found that a simple Zero Energy Cooling Chamber cut tomato losses to about 5%, against about 40% when farmers sold straight after harvest.

The tools that already predict shelf life, such as Empa's Coldtivate, are built for cold rooms with temperature sensors. Most traders in open markets have neither. RipeClock needs only a phone camera and the weather forecast, and it still works when the forecast will not load.

## How it works

```
photo ──► colour analysis (in the browser) ──► ripeness stage
                                                    │
location ─► hourly forecast (Open-Meteo, met.no) ──► T, RH ─┤
                                                    ▼
                         temperature-rate model (Q10) per storage option
                                                    │
                   stock, price, hours needed to sell ─► decision layer
                                                    ▼
                        hours left · kg and ₦ at risk · best action · impact log
```

- **Ripeness from colour.** The browser keeps the strongly coloured pixels (the fruit), drops background and basket, and measures how much of the fruit surface is red, orange or green. That share maps to the USDA tomato colour stages (green, breaker, turning, pink, light red, red), plus an "overripe" flag for dark soft patches. It runs on the phone, so it works on weak data. You can always override the stage by hand.
- **Telling fruit from the background.** Two things pretend to be fruit. The basket is one, and the answer there is texture, described below. Grass and leaves are the other, and texture does not help: background foliage is usually out of focus, so it is smooth and sails through. A real photograph of ripe tomatoes standing on a lawn came back as "Pink, 53% turned red", because two fifths of what the reader counted as fruit was grass, and fake green makes stock look less ripe and therefore longer-lived, which is the dangerous direction to be wrong in. Two changes fix it. Only the middle of the frame is judged, 15% in from each edge, which is where the fruit is if you hold the phone the way the page asks. And the green band stops at hue 105, because unripe tomatoes are a yellow green while grass and leaves run bluer. On the generated grass fixture this moves the reading from "turning" to "light red", and genuinely unripe fruit is untouched.
- **Telling fruit from the basket.** Brown raffia and orange tomato sit in almost the same hue and saturation range, so colour alone cannot separate them. A photo of an empty basket used to come back as a confident "Pink, 54% turned red". The reader now compares every pixel with a blurred copy of the frame: basket weave is fine, high frequency texture, and tomato skin is not. That removes about 92% of weave pixels while keeping the fruit. Two guards sit on top. If the surviving fruit covers less than 8% of the frame, the app says there is not much fruit in shot rather than guessing, and if the median brightness of the fruit is too low it says the photo is too dark to read. Either way it clears any stage left over from the previous photo, so a stale reading from another basket can never be used by mistake.
- **Optional AI damage check.** If `GEMINI_API_KEY` is set, the photo is also sent to Gemini to estimate the fraction of bruised, split or mouldy fruit. That fraction shortens the remaining life.
- **Two weather sources, and a stale cache before giving up.** Open-Meteo first. Its free tier limits by IP address, and a shared host can already be over that limit through nobody's fault: the first call this app ever made from Render came back 429. So if Open-Meteo fails for any reason, the same request goes to the Norwegian Meteorological Institute's Locationforecast, which is free and needs no key. met.no is hourly for about two and a half days and six-hourly after that, so each point is held for the gap it covers rather than counted as one hour. If both are down, the app serves the last forecast it managed to fetch for that place and says on screen that it is not fresh. Only when there is no cache either does it fall back to asking the trader for a reading.
- **Shelf life from temperature.** Ripening and decay speed up with heat. The model uses the Q10 rule: the rate multiplies by Q10 (2.5 here) for every 10 °C rise. Each stage starts with a life budget in days at 25 °C, and every forecast hour spends part of it at that hour's temperature.
- **What each option does to temperature.** Open sun adds a heat load to the fruit. Shade uses air temperature. The clay-pot cooler cools the air toward the wet-bulb temperature, computed from the forecast temperature and humidity (Stull 2011), at 60% efficiency. In humid Lagos air this gives a few degrees, not the 10 °C+ you see in dry climates, and the app reports that honestly.
- **Decision.** Sales are assumed to happen steadily over the hours you say you need. Stock still unsold when life runs out counts as lost. The option that loses the least is recommended, and when two options lose the same amount the easier one wins, because there is no reason to carry baskets to a cooler that saves nothing. If even the best option loses more than a quarter of the stock, RipeClock tells you to sell part of it now to a processor or dryer.

## When there is no forecast

Open-Meteo is not always reachable from a market. If the request fails, RipeClock asks for the temperature you can read off your own phone or a thermometer and holds that reading steady across the next four days. Holding a daytime reading flat is the pessimistic choice, which is the safe direction for someone deciding whether to sell now. The result is labelled on screen as your own reading rather than a forecast.

## Demo mode

The toggle in the header replays a real Open-Meteo response for Lagos, recorded once into `app/demo_forecast.json`. It sets a realistic scenario (4 big baskets of 50 kg, six days to sell), runs the real colour analysis on the sample image, and produces the same numbers on every take. That makes a screen recording repeatable and means the demo does not depend on venue wifi. The screen says "Demo mode, a recorded Lagos forecast" whenever it is on, so a recorded run can never be mistaken for a live one.

The demo price is 40,000 naira for a big raffia basket of round tomatoes, which is what Nairametrics' December 2026 survey of Lagos markets recorded at Mile 12, down from 54,000 naira in November. It sits in `DEMO_PRICE_NAIRA` at the top of the script in `static/index.html`, next to `DEMO_KG_PER_BASKET`, which is 50 because that price is quoted for a big basket rather than a small one. Lagos tomato prices move week to week, so check the figure again before filming and change that one constant. Setting it to 0 leaves the price blank.

## Assumptions (estimates to calibrate)

All of these live at the top of `app/model.py`.

| Constant | Value | Basis |
|---|---|---|
| Q10 | 2.5 | Fresh produce typically 2 to 3 |
| Life at 25 °C, red ripe | 7 days | "About one week on the counter" |
| Life at 25 °C, other stages | 8 to 14 days | Greener fruit still has ripening ahead |
| Sun heat load | +4 °C | Estimate |
| Cooler efficiency | 0.6 | Typical for evaporative coolers |
| Chilling floor | 10 °C | Tomatoes are chill-sensitive below about 10 °C |

**How we would check it:** keep two or three baskets from the same delivery in sun, shade and a clay-pot cooler; photograph them twice a day; record the hour each becomes unsellable; and fit the stage budgets and Q10 to those results.

These numbers are estimates to be calibrated against real baskets. They are not measurements, and the app says so on screen.

## Run it

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
# open http://localhost:8000
pytest -q
```

`static/sample.jpg` is a generated reference image, not a photograph of a real market, and it is there so the colour reader can be exercised without a camera. Use a real photo of real fruit for the demo video.

Optional: `export GEMINI_API_KEY=...` to turn on the AI damage check. The key is never committed; on Render it goes in the environment settings.

Deploy on Render: the included `render.yaml` sets the build and start commands.

One caveat worth knowing: the impact log is a file on disk, and a free Render service has no persistent disk, so the running total resets when the service redeploys or wakes from sleep. The per-run numbers are unaffected. A pilot would move that log to a database.

## API

- `POST /api/plan` with `{stage, lat, lon, baskets, kg_per_basket, price_per_basket, hours_to_sell}` returns hours left per option, expected kg and ₦ lost, the best action, a 72 h forecast, and a `forecast_source` of `live`, `manual` or `demo`. Add `manual_temp_c` to work without a forecast, or `demo: true` to replay the recorded one. Returns 503 with `error: "no_forecast"` when the weather service cannot be reached and no manual reading was given.
- `POST /api/vision` with `{image_b64}` returns the optional AI damage estimate.
- `POST /api/log` and `GET /api/impact` record and total the kg saved.

## What changed in this pass

Bugs found by testing, and fixed:

- **The forecast started at the wrong hour away from Lagos.** The old code worked out "now" by adding a fixed hour to UTC. That is wrong at every longitude except West Africa, and wrong for one hour every night even in Lagos. It now asks Open-Meteo for local time and finds the current hour from the timestamps the API returns, so "Use my location" is correct anywhere.
- **A weather outage was a dead end.** The API returned a bare 502 and the page showed the raw error. There is now the manual reading path described above.
- **You could not set the ripeness stage without a photo first.** The stage control was hidden until an image had been analysed. It is now a colour strip that is always available.
- **The naira sign did not render.** No system font in the stack carried U+20A6. The app now self-hosts subsetted Inter and Fraunces, including that glyph, at about 50 KB in total.
- **A corrupt line in the impact log crashed `GET /api/impact`.** Bad lines are skipped.
- **The Gemini damage fraction was trusted blindly.** It is now clamped to 0 to 1.

One deliberate change to the decision layer, which does not touch any model constant: when two storage options would lose the same amount of stock, the recommendation is now the one that costs the trader less work. Previously a tie went to the option with the most hours, so the app could tell you to set up a clay-pot cooler when moving the basket into shade saved exactly as much. Q10, the stage life budgets, the sun heat load, the cooler efficiency and the chilling floor are all unchanged.

The interface was rebuilt. It is one page, no framework, self-hosted fonts, and about 31 KB of HTML with the script and styles inline. The tomato on the first screen empties as the remaining hours fall, and tilts with the phone. Tap targets are at least 44 px, text meets WCAG AA contrast, and every animation is dropped under `prefers-reduced-motion`.

Testing found three more faults in the colour reader, all fixed and all covered by `tests/colour_reader_suite.py`:

- An empty basket read as "Pink, 54% turned red". Fixed by the texture test and the coverage guard described above.
- Unripe green fruit in shade read as **overripe**, because any dark pixel counted as rot. Rot is dull as well as dark, so the test now needs low saturation too, and a photo that is dark overall is rejected instead of classified.
- Genuinely rotten fruit read as **red ripe**, because the rule that throws away bare brown wood was discarding the rotten patches first. Wood and rot share a colour but not a texture, so dull smooth patches are now exempt from the wood rule. Healthy fruit scores under 0.012 on the dark fraction and rotten fruit scores 0.25, against a threshold of 0.08.

The reader takes about 4.5 ms per photo on a desktop core, so it stays well inside a frame even on a slow phone.

## Tests

```bash
pytest -q                               # 18 backend tests, no network needed

pip install -r requirements-dev.txt     # for the browser suites
python tests/make_fixtures.py
uvicorn app.main:app --port 8000 &
RIPECLOCK_FORECAST_URL=https://127.0.0.1:9/down uvicorn app.main:app --port 8001 &
python tests/browser_suite.py           # 20 checks against a real browser
python tests/colour_reader_suite.py     # 6 colour-reader cases
```

The browser suite drives the real page through a photo, a hand-set stage, geolocation, an empty price, a genuine weather outage on the second server and recovery from it, demo repeatability, logging, tap target sizes and overflow at 320 px and 360 px.

## What's next

- Calibrate the model with real baskets (see above).
- A WhatsApp version: send a photo, get the clock back.
- Add pepper, okra and onion, which have the same problem.
- A map of nearby processors and dryers for the "sell part of it now" case.

## Sources

- PwC, *X-raying the Nigerian tomato industry*.
- Feed the Future Innovation Lab for Food Security Policy, *Reducing Post-Harvest Losses in Tomatoes*, Policy Research Brief 92, 2019.
- *Preliminary study on improved postharvest practices for tomato loss reduction in Nigeria, Rwanda and India*, African Journal of Science, Technology, Innovation and Development 14(6), 2022.
- Empa, Coldtivate (YourVCCA).
- Stull, R. (2011). Wet-bulb temperature from relative humidity and air temperature. *Journal of Applied Meteorology and Climatology* 50, 2267-2269.
- Open-Meteo forecast API.
- MET Norway Locationforecast API, used as the backup source. Data from the Norwegian Meteorological Institute, licensed CC BY 4.0.

Fonts: Inter and Fraunces, both SIL Open Font License, subsetted into `static/fonts`.
