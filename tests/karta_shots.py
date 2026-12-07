"""Screenshots of karta.html (the map drawn only by MapLibre) next to index.html, with the real map file and today's data.
Only for checking the new map by eye before it is used (7.12.2026). Writes PNGs and errors.txt to the folder given."""
import asyncio, os, sys
from playwright.async_api import async_playwright

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site")
OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots"
BASE = "https://dimana200.github.io/avtoban-alert-bg/"


async def local(route):
    # the page and our own files from this branch; everything else (map file, fonts, libraries) from the internet
    path = route.request.url.split("/avtoban-alert-bg/", 1)[1].split("?")[0] or "index.html"
    f = os.path.join(SITE, path)
    if os.path.isfile(f):
        await route.fulfill(path=f)
    else:
        await route.continue_()


VIEWS = [  # name, Leaflet zoom, lat, lon
    ("bulgaria", 7, 42.7, 25.3),
    ("sofia-12", 12, 42.69, 23.32),
    ("sofia-16", 16, 42.6955, 23.3275),
    ("varna-14", 14, 43.2105, 27.9135),
    ("nesebar-16", 16, 42.6595, 27.7340),
]


async def main():
    os.makedirs(OUT, exist_ok=True)
    errors = []
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        for page, q, tag in (("karta.html", "?app=1&gl=1&v=9999", "app-nova"), ("index.html", "?app=1&gl=1&v=9999", "app-stara"),
                             ("karta.html", "", "sait-nova")):
            ctx = await b.new_context(viewport={"width": 412, "height": 860} if "app" in tag else {"width": 1280, "height": 800},
                                      device_scale_factor=2 if "app" in tag else 1, is_mobile="app" in tag, has_touch="app" in tag)
            pg = await ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            await pg.route(BASE + "**", local)
            await pg.goto(BASE + page + q)
            await pg.wait_for_timeout(9000)
            for name, z, lat, lon in VIEWS:
                if page == "karta.html":
                    await pg.evaluate("([z, a, o]) => glMap.jumpTo({ center: [o, a], zoom: z - 1 })", [z, lat, lon])
                else:
                    await pg.evaluate("([z, a, o]) => map.setView([a, o], z, { animate: false })", [z, lat, lon])
                await pg.wait_for_timeout(6000)
                await pg.screenshot(path=os.path.join(OUT, f"{tag}-{name}.png"))
            if tag == "app-nova":
                # drive view: the app sends the car every second (Тракия near Пловдив, 120 km/h, heading east)
                for i in range(6):
                    await pg.evaluate("i => window.drive(42.105 + i * 0.0003, 24.95 + i * 0.0045, 120, 80, 140)", i)
                    await pg.wait_for_timeout(1000)
                await pg.wait_for_timeout(5000)
                await pg.screenshot(path=os.path.join(OUT, f"{tag}-shofirane.png"))
                street = await pg.evaluate("window.streetAt(42.1068, 24.9725)")
                errs.append("streetAt: " + repr(street))
            errors.append(f"{tag}: {errs}")
            await ctx.close()
        await b.close()
    with open(os.path.join(OUT, "errors.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(errors) + "\n")
    print("\n".join(errors))


asyncio.run(main())
