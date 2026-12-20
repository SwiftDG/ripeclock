"""Push the in-browser colour reader at the cases that break it.

Not pytest. Needs the generated images and a running server:

    python tests/make_fixtures.py
    uvicorn app.main:app --port 8000 &
    python tests/colour_reader_suite.py

Each case loads in a fresh page, so a stale stage from the previous image
cannot mask a failure.
"""
import asyncio
import sys

from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:8000/"
CHROME = "/usr/bin/google-chrome"

CASES = [
    ("ripe_in_basket",  {"red", "light_red"}),
    ("green_in_basket", {"green", "breaker"}),
    ("mixed_turning",   {"turning", "pink", "light_red"}),
    ("overripe_spots",  {"overripe"}),
    ("basket_only",     {"__reject__"}),
    ("dim_light",       {"__reject__"}),
    ("ripe_on_grass",   {"red", "light_red"}),
]


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        pg = await (await b.new_context(viewport={"width": 360, "height": 760})).new_page()
        ok = 0
        for name, expect in CASES:
            await pg.goto(BASE, wait_until="networkidle")
            await pg.evaluate(f"loadImg('/static/testdata/{name}.jpg')")
            await pg.wait_for_timeout(700)
            read = (await pg.inner_text("#stageRead")).strip().replace("\n", " ")
            stage = await pg.evaluate("stage")
            if "__reject__" in expect:
                good = stage is None and ("Not much fruit" in read or "Too dark" in read)
            else:
                good = stage in expect
            ok += good
            print(("PASS" if good else "FAIL"), f"{name:18s} -> {str(stage):10s} | {read[:62]}")
        print(f"\n{ok}/{len(CASES)} colour-reader cases behaved as expected")
        await b.close()
        sys.exit(0 if ok == len(CASES) else 1)


if __name__ == "__main__":
    asyncio.run(main())
