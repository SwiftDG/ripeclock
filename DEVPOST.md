# Devpost submission text (Theme Track: Rethinking Waste)

Everything below is ready to paste. Fill the two placeholders marked `PASTE_`.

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
- Tested with 18 backend tests and a browser suite that drives the real page through a photo, a hand-set stage, geolocation, an empty price, a genuine weather outage and recovery, and layout at 320 px and 360 px.

## Challenges we ran into
Getting the colour analysis to ignore the brown basket, which sits in almost the same hue range as orange tomatoes. We had to separate them by saturation and brightness.

Being honest about the physics. Evaporative coolers work far better in dry northern Nigeria than in humid Lagos, so the model computes the real cooling from humidity instead of assuming a fixed drop. The honest answer is a few degrees, and the app shows that rather than a brochure number.

Testing found that the forecast was reading the wrong hour anywhere outside West Africa, because the first version worked out "now" by adding a fixed offset to UTC. It now takes local time from the API. That bug would have silently skewed every result for a user who pressed "Use my location".

## What we learned
How much of food loss is a timing problem. The cheap fixes already exist. What is missing is knowing early enough that a basket is running out of time.

Also that a tool for a market has to assume the network is not there. Designing the offline path changed the product more than any feature we planned.

## What's next for RipeClock
Calibrate the model with side-by-side baskets, release a WhatsApp version (send a photo, get the clock back), add pepper, okra and onion, and add a map of nearby processors and dryers.

## Built with
python, fastapi, javascript, html, svg, open-meteo, gemini, render

## Links
- Live app: PASTE_RENDER_URL_HERE
- Repository: PASTE_GITHUB_URL_HERE
- Demo video: PASTE_YOUTUBE_UNLISTED_URL_HERE
