"""Chromium Studio measurements on an isolated app. No network throttling.

Load times run from navigation start to a rendered canvas and two animation frames.
Mode times run from click. Product times start with navigation from Shop. Resource
sizes are browser transferSize values for static assets at the end of each pass.
"""
import json
import os
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


BASE = os.environ.get("SADU_BASE_URL", "http://127.0.0.1:3000").rstrip("/")
if urlsplit(BASE).hostname not in {"localhost", "127.0.0.1", "::1"}:
    raise ValueError("Use a disposable local app")


def metric(page, selector=None, product=None):
    if product:
        page.locator("#choose-textile").click()
        page.locator(f'.market-product[data-product="{product}"]').click()
        page.wait_for_url(f"**/studio?product={product}")
    elif selector:
        page.locator(selector).evaluate("""element => element.addEventListener('click',
            () => performance.mark('switch'), {once:true, capture:true})""")
        page.locator(selector).click()
    else:
        page.goto(BASE + "/studio?product=scarf", wait_until="domcontentloaded")
    page.wait_for_function("""selector => {
        const canvas = document.querySelector('#weave[aria-busy=false] canvas');
        return canvas && canvas.width && (!selector || document.querySelector(selector)
            .getAttribute('aria-pressed') === 'true');
    }""", arg=selector)
    return page.evaluate("""async selector => {
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        const start = selector ? performance.getEntriesByName('switch').at(-1).startTime : 0;
        return Math.round(performance.now() - start);
    }""", selector)


def measure(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
    failures = []
    page.on("pageerror", lambda error: failures.append(str(error)))
    page.on("response", lambda response: failures.append((response.status, urlsplit(response.url).path))
            if response.status >= 400 else None)
    for cache in ("cold", "warm"):
        load = metric(page)
        page.wait_for_load_state("networkidle")
        assets = page.evaluate("""() => performance.getEntriesByType('resource')
            .filter(r => new URL(r.name).pathname.startsWith('/static/'))
            .map(r => ({path:new URL(r.name).pathname, bytes:r.transferSize}))""")
        switches = {}
        for product in ("dress", "pillow", "bookmark", "scarf"):
            switches[product] = metric(page, product=product)
        for mode in ("flat", "mock", "model"):
            switches[mode] = metric(page, f"#{mode}-mode")
        assert not failures, failures
        print(json.dumps(dict(width=width, cache=cache, load_ms=load, switches_ms=switches,
                              static_requests=len(assets), transfer_bytes=sum(a["bytes"] for a in assets),
                              transfers=sum(a["bytes"] > 0 for a in assets))), flush=True)
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        for width in (1440, 390):
            measure(browser, width)
        browser.close()
