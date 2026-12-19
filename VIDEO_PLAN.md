# RipeClock demo video (2:45, no faces)

The rules say 2 to 3 minutes, showing the project working. Aim for 2:40–2:50.

## The feel
Slow, warm and a little tense at the start (heat, a ticking clock), then crisp and clean once the app appears. Use real sound: market ambience under the opening, a soft tick that speeds up, then a calm beat when the app takes over. Text captions do the talking, with an AI voice reading the script below. You never appear on screen.

## Shot list

| Time | Picture | Sound / words on screen |
|---|---|---|
| 0:00–0:15 | **Blender intro.** A basket of tomatoes in harsh sun, heat haze rising, slow push-in. A clock face fades in over the basket and its hand starts moving. | Low drone, ticking getting louder. Title at 0:12: **RipeClock** |
| 0:15–0:38 | **The problem.** Stock footage: a busy open market, piles of tomatoes, close-ups of a split or rotting tomato (hands only). | VO lines 1–3. On screen: "45% of Nigeria's fresh tomatoes were lost in 2017 (PwC)" |
| 0:38–0:50 | **The gap.** A simple card: "Cold-room apps exist. Market traders don't have cold rooms." | VO line 4 |
| 0:50–1:05 | **Phone screen recording.** Open RipeClock, tap Take photo, photograph real tomatoes (your kitchen is fine). The stage bar lights up. | VO line 5. Caption arrow: "Ripeness read from colour, on the phone" |
| 1:05–1:20 | Fill in 4 baskets, 25 kg, today's price, 96 hours. Tap **Start the clock**. The countdown animates. | VO line 6 |
| 1:20–1:45 | Zoom into the three options. The BEST card is highlighted (cooler or shade). Show the kg and ₦ lines. | VO lines 7–8. Caption: "Cooling worked out from live humidity" |
| 1:45–1:58 | Tap **I did this**. The impact counter goes up. | VO line 9 |
| 1:58–2:22 | **How it works.** Animated diagram (from the README): photo → colour stage; forecast → temperature and humidity; Q10 rate model → hours; decision → action. | VO lines 10–11 |
| 2:22–2:40 | **Impact and next steps.** Card: "Measured in kilograms kept out of the bin." Then: "Next: WhatsApp version · calibrate with real baskets · peppers and onions." | VO line 12 |
| 2:40–2:48 | End card: RipeClock logo, repo link, "Arbiter Hacks V1 · Rethinking Waste". | Clock stops ticking. Silence. |

## Voice-over script (about 330 words)

1. "In open markets across Nigeria, tomatoes start losing value the moment they're picked."
2. "Heat speeds up ripening and rot. A basket that would last a week in a cool room can be gone in three days under the sun."
3. "PwC estimated that about forty-five percent of Nigeria's fresh tomatoes were lost in 2017."
4. "Tools that predict shelf life already exist, but they're built for cold rooms with sensors. Most market traders don't have either."
5. "RipeClock needs one photo. It reads how ripe the basket is from the colour of the fruit, right on the phone."
6. "Then it pulls the live forecast for where you are and starts the clock: how many hours of fresh sale this basket has left."
7. "It compares the choices a trader actually has today: leave it in the sun, move it into shade, or put it in a clay-pot cooler."
8. "The cooler's effect is worked out from the real humidity, so in damp Lagos air it tells you the honest number, not a brochure number. And it shows the kilograms and naira each choice saves."
9. "When the trader acts, RipeClock logs the food kept out of the bin."
10. "Under the hood, ripeness comes from colour analysis mapped to standard tomato colour stages, with an optional AI check for bruised or mouldy fruit."
11. "Shelf life comes from a temperature-rate model that spends each basket's life hour by hour against the forecast."
12. "We'll measure success in kilograms sold fresh instead of thrown away. Next, we're calibrating it with side-by-side baskets, building a WhatsApp version, and adding peppers and onions. Because most food loss isn't a technology problem. It's a timing problem."

## How to make it

**1. Record the phone screen**
- Android: pull down the quick settings and tap **Screen recorder** (turn on "show touches"). iPhone: Control Centre → Screen Recording.
- Open your deployed RipeClock link in Chrome. Take the photo of real tomatoes. Do the full flow slowly, twice, so you have a clean take.
- Do the run in daylight. It doesn't need to be a market; a kitchen counter or a tray is fine.

**2. Stock footage for the market shots** (free, licensed for reuse, no attribution required)
- pexels.com/videos: search "tomatoes market", "african market", "vegetable market", "rotten tomato".
- Pick clips with hands or produce, not faces.

**3. Voice**
- Paste the script into CapCut's **Text to speech** (free), or ElevenLabs' free tier. Pick a calm, warm voice, not an ad voice. Export one line at a time so it's easy to line up with the shots.

**4. Music**
- CapCut's built-in library or the YouTube Audio Library (free). Search "cinematic tension" for the opening and "minimal ambient" for the app part. Keep the music low under the voice.

**5. Edit in CapCut (desktop or phone)**
- 16:9, 1080p. Put the phone recording in the middle of a dark background with a soft shadow, so it looks like a product shot.
- Use **Auto captions** on the voice track, then fix any spelling. Big, bold, two lines max.
- Add **zoom-ins** (keyframes) on the countdown, the BEST card and the impact counter.
- Add a tick sound under the countdown animation.
- Export, upload to **YouTube as Unlisted**, and paste the link into Devpost.

## Blender intro: handoff prompt for a new Claude chat

Paste this into a new chat, and attach any of your own .blend files you want it to use as examples.

```
I need a Blender Python script (Blender 4.x, Cycles or EEVEE) that builds and renders a 15-second, 1920x1080, 30 fps intro for a hackathon demo video. No people.

Scene:
- A woven basket (a simple procedural cylinder with a wicker-like texture is fine) full of about 40 tomatoes. Tomatoes: slightly squashed spheres with a glossy red material, a few orange and one green, each with a small green star-shaped stem.
- Harsh late-afternoon sun from a low angle (Sun lamp, warm colour, strong shadows), a plain dusty-orange ground plane, and a soft warm sky.
- Heat haze: a subtle animated displacement or refraction plane in front of the camera, or a compositor wave distortion.
- Camera: slow push-in from a wide shot to a close-up over the full 15 seconds, slight handheld drift.
- From second 8, a semi-transparent clock face (a thin white circle with 12 ticks and one hand) fades in over the basket, and the hand starts rotating, speeding up slightly.
- Last 2 seconds: fade to black.

Give me one script I can paste into Blender's Scripting tab and run, which sets up everything, keyframes the animation, and sets the render output to an MP4 (FFmpeg, H.264). Explain any settings I should change if my laptop is slow (e.g. switch to EEVEE, lower samples).
```
