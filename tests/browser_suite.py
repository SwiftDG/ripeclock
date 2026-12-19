"""End to end checks against a running RipeClock.

These are not pytest tests. They drive a real browser, so they need servers up
and playwright installed (see requirements-dev.txt):

    uvicorn app.main:app --port 8000 &
    RIPECLOCK_FORECAST_URL=https://127.0.0.1:9/down uvicorn app.main:app --port 8001 &
    python tests/browser_suite.py

Port 8001 has a deliberately dead weather endpoint, so the outage path is
exercised for real rather than mocked.
"""
import asyncio
import sys

from playwright.async_api import async_playwright

LIVE = "http://127.0.0.1:8000/"
DEAD = "http://127.0.0.1:8001/"
CHROME = "/usr/bin/google-chrome"
results = []


def check(name, cond, extra=""):
    results.append(("PASS" if cond else "FAIL", name, extra))


async def newpage(b, w=360, h=760, geo=None, perms=None):
    ctx = await b.new_context(viewport={"width": w, "height": h},
                              geolocation=geo, permissions=perms or [])
    pg = await ctx.new_page()
    pg._errs = []
    pg.on("pageerror", lambda e: pg._errs.append(str(e)))
    pg.on("console", lambda m: pg._errs.append(m.text)
          if m.type == "error" and "503" not in m.text else None)
    return pg


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])

        pg = await newpage(b)
        await pg.goto(LIVE, wait_until="networkidle")
        await pg.click('#strip button[data-s="green"]')
        check("a stage can be set with no photo at all", await pg.evaluate("stage") == "green")
        await pg.click("#runBtn")
        await pg.wait_for_selector("#result:not(.hidden)", timeout=20000)
        check("a plan runs from a hand-set stage", True)
        check("no script errors on the hand-set path", not pg._errs, str(pg._errs[:2]))

        pg2 = await newpage(b)
        await pg2.goto(LIVE, wait_until="networkidle")
        await pg2.click('#strip button[data-s="red"]')
        await pg2.fill("#hours", "144")
        await pg2.click("#runBtn")
        await pg2.wait_for_selector("#result:not(.hidden)", timeout=20000)
        best = await pg2.inner_text("#bestWrap")
        check("an empty price shows no naira figure", "\u20a6" not in best, best.replace("\n", " ")[:70])
        check("an empty price still shows kilograms", "kg" in best or "nothing spoils" in best)

        pg3 = await newpage(b, geo={"latitude": 9.0765, "longitude": 7.3986}, perms=["geolocation"])
        await pg3.goto(LIVE, wait_until="networkidle")
        await pg3.click("#locBtn")
        await pg3.wait_for_function("document.getElementById('where').textContent.includes('9.0')",
                                    timeout=10000)
        check("use my location updates the coordinates", "9.076" in await pg3.inner_text("#where"))
        await pg3.click('#strip button[data-s="pink"]')
        await pg3.click("#runBtn")
        await pg3.wait_for_selector("#result:not(.hidden)", timeout=20000)
        check("a plan runs at the new location", True)

        runs, flag, hrs = [], "", ""
        for _ in range(2):
            pgd = await newpage(b)
            await pgd.goto(LIVE, wait_until="networkidle")
            await pgd.click("#demoBtn")
            await pgd.wait_for_selector("#result:not(.hidden)", timeout=25000)
            await pgd.wait_for_timeout(500)
            runs.append((await pgd.inner_text("#bestWrap")).strip())
            flag = await pgd.inner_text("#srcWrap")
            hrs = await pgd.input_value("#hours")
            await pgd.context.close()
        check("demo mode repeats identically", runs[0] == runs[1])
        check("demo mode is labelled on screen", "recorded" in flag.lower(), flag)
        check("demo mode presets the scenario", hrs == "144", hrs)

        pgo = await newpage(b)
        await pgo.goto(DEAD, wait_until="networkidle")
        await pgo.click('#strip button[data-s="red"]')
        await pgo.click("#runBtn")
        await pgo.wait_for_selector("#offline:not(.hidden)", timeout=20000)
        check("an outage reveals the manual reading entry", True)
        check("the outage message says what to do",
              "temperature" in (await pgo.inner_text("#err")).lower())
        await pgo.fill("#mt", "34")
        await pgo.fill("#mh", "75")
        await pgo.click("#offBtn")
        await pgo.wait_for_selector("#result:not(.hidden)", timeout=20000)
        check("a manual reading produces a plan", "34" in await pgo.inner_text("#weather"))
        check("a manual result is labelled as yours",
              "own reading" in (await pgo.inner_text("#srcWrap")).lower())
        check("the manual entry hides once it worked",
              "hidden" in (await pgo.get_attribute("#offline", "class")))
        check("no script errors on the outage path", not pgo._errs, str(pgo._errs[:2]))

        pgl = await newpage(b)
        await pgl.goto(DEAD, wait_until="networkidle")
        await pgl.click('#strip button[data-s="red"]')
        await pgl.click("#runBtn")
        await pgl.wait_for_selector("#offline:not(.hidden)", timeout=15000)
        await pgl.fill("#mt", "36")
        await pgl.click("#offBtn")
        await pgl.wait_for_selector("#result:not(.hidden)", timeout=15000)
        before = await pgl.inner_text("#iKg")
        await pgl.click("#doneBtn")
        await pgl.wait_for_function("document.getElementById('logged').textContent.length>0",
                                    timeout=10000)
        await pgl.wait_for_timeout(900)
        check("logging raises the kilogram counter",
              float(await pgl.inner_text("#iKg")) > float(before))

        pgt = await newpage(b)
        await pgt.goto(LIVE, wait_until="networkidle")
        small = await pgt.evaluate("""() => {
          const out = [];
          document.querySelectorAll('button,input,select,a').forEach(el => {
            if (el.offsetParent === null) return;
            const r = el.getBoundingClientRect();
            if (r.height > 0 && r.height < 44) out.push(el.id || el.className || el.tagName);
          });
          return out;
        }""")
        check("every visible control is at least 44px tall", not small, str(small))

        for w in (320, 360):
            pgw = await newpage(b, w=w)
            await pgw.goto(LIVE, wait_until="networkidle")
            await pgw.click("#demoBtn")
            await pgw.wait_for_selector("#result:not(.hidden)", timeout=25000)
            over = await pgw.evaluate(
                "document.documentElement.scrollWidth - document.documentElement.clientWidth")
            check(f"no sideways scrolling at {w}px", over <= 0, f"overflow {over}px")
            await pgw.context.close()

        await b.close()


if __name__ == "__main__":
    asyncio.run(main())
    width = max(len(n) for _, n, _ in results)
    for status, name, extra in results:
        print(f"{status}  {name:<{width}}  {extra if status == 'FAIL' else ''}")
    failed = sum(1 for s, _, _ in results if s == "FAIL")
    print(f"\n{len(results) - failed}/{len(results)} passed")
    sys.exit(1 if failed else 0)
