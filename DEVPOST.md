# Devpost submission text (Theme Track: Rethinking Waste)

Everything below is ready to paste. Only the YouTube link is still missing.

---

## Project name
RipeClock

## Tagline (short description)
A sell-by clock for tomato traders with no cold room: one photo and the weather forecast tell you how many hours your basket has left and which cheap fix saves the most food.

## Track
Theme Track: Rethinking Waste

## The waste problem, and how success would be measured (required for Theme Track)
We targeted tomatoes that rot in Nigerian open markets before they are sold. PwC estimated that about 45% of fresh tomatoes produced in Nigeria in 2017 were lost, and traders have no way to see how fast heat is using up a basket's life, so they act too late. RipeClock tells a trader how many hours a basket has left and which low-cost action, shade or a clay-pot evaporative cooler, keeps the most of it sellable. We would measure success as kilograms of tomatoes sold fresh instead of thrown away: the app logs the kilograms each action saves, and in a pilot we would compare one trader's weekly spoilage before and after using it, alongside side-by-side baskets kept in sun, shade and a cooler to check the predictions against what actually happens.

## What it does
Take a photo of a basket. RipeClock reads ripeness from the colour of the fruit, pulls the live temperature and humidity forecast for your location, and shows how many hours of fresh sale the basket has left if you leave it in the sun, move it into shade, or put it in a clay-pot cooler. Enter how many baskets you have, the price, and how long you need to sell them, and it shows the kilograms and naira each option saves and recommends the best one. When two options save the same amount it recommends the easier one, because there is no reason to carry baskets to a cooler that saves nothing. If even the best option cannot save the stock, it tells you to sell part of it now to a processor. Every action you log adds to a running total of food kept out of the bin.

It also works when the forecast will not load. Markets are exactly where mobile data fails, so if Open-Meteo cannot be reached the app asks for the temperature you can read off your own phone and works from that, labelling the result as your reading rather than a forecast.

## How we built it
- FastAPI backend in Python, mobile-first web page in plain HTML and JavaScript, no framework, deployed on Render.
- Ripeness: colour analysis in the browser. It keeps the fruit pixels, drops the basket and background, and maps the share of red surface to the USDA tomato colour stages. It runs on the phone, so it works on weak data, and the stage can always be set by hand.
- Optional damage check with Gemini vision (bruised, split or mouldy fruit), which shortens the remaining life.
- Shelf life: a temperature-rate (Q10) model that spends each stage's life budget hour by hour over the Open-Meteo forecast.
- The clay-pot cooler's effect is computed from the forecast humidity using the wet-bulb temperature (Stull 2011). In humid Lagos air it gives a few degrees of cooling, and the app says so.
- A decision layer turns the hours into kilograms and naira at risk, and picks the best action.
- Two weather sources. Open-Meteo first, MET Norway's Locationforecast if that fails, then the last forecast we managed to fetch, labelled on screen as not fresh. met.no goes six-hourly after about two and a half days, so each point is held for the gap it covers rather than counted as one hour.
- Tested with 50 checks: 24 backend tests under pytest, 20 that drive a real browser, and 6 that push the colour reader at the cases that break it.

## Challenges we ran into
Telling the brown basket from orange fruit. Raffia and ripe tomato sit in almost the same hue and saturation range, so no colour threshold separates them, and a photo of an empty basket came back as a confident "Pink, 54% turned red". The fix was texture rather than colour: basket weave is fine, high-frequency detail and tomato skin is not, so every pixel is compared with a blurred copy of the frame. That drops about 92% of the weave.

Being honest about the physics. Evaporative coolers work far better in dry northern Nigeria than in humid Lagos, so the model computes the real cooling from the forecast humidity instead of assuming a fixed drop. The honest answer is a few degrees, and the app shows that rather than a brochure number.

Testing found the forecast was reading the wrong hour anywhere outside West Africa, because the first version worked out "now" by adding a fixed offset to UTC. That would have silently skewed every result for anyone who pressed "Use my location", with nothing on screen looking wrong.

The last bug only appeared in production. The deployed app could not reach Open-Meteo at all, while the same code worked locally and Open-Meteo answered in 230 ms. Rather than guess, we shipped a diagnostic endpoint that reports what the host resolves and what the real error was. It came back 429 Too Many Requests: Open-Meteo's free tier limits by IP address, a free Render instance shares its outbound IP with other tenants, and that IP was already over the limit. No amount of fixing our own code would have solved it, so the forecast now falls back to MET Norway, then to the last forecast it managed to fetch, then to asking the trader for a reading. The offline path we built for traders with no signal turned out to be the thing that kept the deployed app working.

## What we learned
How much of food loss is a timing problem. The cheap fixes already exist. What is missing is knowing early enough that a basket is running out of time.

Also that a tool for a market has to assume the network is not there. Designing the offline path changed the product more than any feature we planned.

## What's next for RipeClock
Calibrate the model with side-by-side baskets, release a WhatsApp version (send a photo, get the clock back), add pepper, okra and onion, and add a map of nearby processors and dryers.

## Built with
python, fastapi, javascript, html, svg, open-meteo, gemini, render

## Links
- Live app: https://ripeclock.onrender.com
- Repository: https://github.com/SwiftDG/ripeclock
- Demo video: PASTE_YOUTUBE_UNLISTED_URL_HERE
