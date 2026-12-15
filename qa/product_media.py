"""Browser regression checks for storefront media bounds and fallback behavior.

Run with: CHROMIUM_PATH=/usr/bin/chromium python qa/product_media.py
The target defaults to http://127.0.0.1:3000; set SADU_BASE_URL to override.
"""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urljoin
from playwright.sync_api import expect, sync_playwright

BASE_URL = os.environ.get("SADU_BASE_URL", "http://127.0.0.1:3000")
EVIDENCE = Path(os.environ.get("SADU_MEDIA_EVIDENCE", "qa/output/product-media"))
VIEWPORTS = (320, 390, 430, 768, 1024, 1280, 1440, 1920)
LOCALES = ("en", "ar")


def media_bounds(page):
    return page.locator(".product-media").evaluate_all("""nodes => nodes.map(node => {
      const rect = el => { const r=el.getBoundingClientRect(); return {x:r.x,y:r.y,right:r.right,bottom:r.bottom,width:r.width,height:r.height}; };
      const outer=rect(node), frame=node.querySelector('.product-media-frame');
      const inner=frame ? rect(frame) : null;
      const canvas=frame?.querySelector('canvas');
      const img=frame?.querySelector('img');
      const art=canvas ? rect(canvas) : img ? rect(img) : null;
      const eps=1.5;
      const inside=(a,b) => !a || !b || (a.x >= b.x-eps && a.y >= b.y-eps && a.right <= b.right+eps && a.bottom <= b.bottom+eps);
      return {outer,inner,art,canvas:!!canvas,img:!!img,insideFrame:inside(art,inner),insideOuter:inside(inner,outer)&&inside(art,outer)};
    })""")


def assert_no_horizontal_overflow(page, width, locale):
    metrics = page.evaluate("""() => ({doc:document.documentElement.scrollWidth,body:document.body.scrollWidth, viewport:innerWidth})""")
    assert metrics["doc"] <= width and metrics["body"] <= width, f"{locale} {width}px horizontal overflow: {metrics}"


def check_app_manifest(page):
    url = page.locator('link[rel="manifest"]').evaluate("link => link.href")
    response = page.request.get(url)
    assert response.ok and response.headers["content-type"].startswith("application/manifest+json")
    manifest = response.json()
    assert manifest["display"] == "standalone"
    assert manifest["start_url"] == manifest["scope"] == "/"
    theme = manifest["theme_color"]
    expect(page.locator('meta[name="theme-color"]')).to_have_attribute("content", theme)
    color = "rgb(%d, %d, %d)" % tuple(bytes.fromhex(theme.lstrip("#")))
    expect(page.locator(".top")).to_have_css("background-color", color)
    expect(page.locator("html")).to_have_css("background-color", color)
    expect(page.locator("body")).to_have_css("background-color", color)

    icons = [(urljoin(url, item["src"]), item["sizes"]) for item in manifest["icons"]]
    assert {"192x192", "512x512"} <= {size for _, size in icons}
    icons.append((page.locator('link[rel="apple-touch-icon"]').evaluate("link => link.href"), "180x180"))
    for src, size in icons:
        actual = page.evaluate("""async src => {
            const image = new Image();
            image.src = src;
            await image.decode();
            return image.naturalWidth + "x" + image.naturalHeight;
        }""", src)
        assert actual == size, (src, size, actual)


def check_opening(browser):
    page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="no-preference")
    page.goto(BASE_URL, wait_until="domcontentloaded")
    opening = page.locator(".loom-opening")
    expect(opening).to_be_visible()
    expect(opening.locator("button")).to_have_count(0)
    # A decorative animation ending must not remove the splash before its fade.
    page.wait_for_function("""() => {
        const title = document.querySelector('.loom-place');
        return title && getComputedStyle(title).opacity === '1';
    }""", timeout=4000)
    expect(opening).to_have_css("opacity", "1")
    page.screenshot(path=EVIDENCE / "opening-mobile.png")
    page.wait_for_function("""() => {
        const intro = document.querySelector('.loom-opening');
        return intro && Number(getComputedStyle(intro).opacity) < 0.8;
    }""", timeout=4500)
    expect(opening).to_have_count(0, timeout=2000)
    page.locator("#sample-mode").click()
    expect(page.locator(".product-media-frame canvas")).to_have_count(4)
    page.reload()
    expect(opening).to_have_count(0)
    # Returning to a section should not replay its animation.
    page.evaluate("""() => {
        window.reveals = 0;
        document.querySelector('.market-story').addEventListener('animationstart', event => {
            if (event.target === event.currentTarget) window.reveals++;
        });
    }""")
    notes = page.locator(".market-story")
    notes.scroll_into_view_if_needed()
    page.wait_for_function("() => window.reveals === 1", timeout=2000)
    notes.evaluate("el => Promise.all(el.getAnimations().map(animation => animation.finished))")
    page.locator(".market-hero").scroll_into_view_if_needed()
    expect(notes).not_to_be_in_viewport()
    notes.scroll_into_view_if_needed()
    expect(notes).to_be_in_viewport()
    notes.evaluate("el => Promise.all(el.getAnimations().map(animation => animation.finished))")
    assert page.evaluate("window.reveals") == 1
    page.goto(BASE_URL + "/?intro=1")
    opening.click()
    expect(opening).to_have_count(0, timeout=1500)
    page.locator("#sample-mode").click()
    expect(page.locator(".product-media-frame canvas")).to_have_count(4)
    page.close()


def check_locale(browser, locale):
    page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1, reduced_motion="reduce")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    # Exercise the real third-party navigation contract without depending on YouTube in CI.
    embeds = []
    def player_request(route):
        embeds.append(route.request.url)
        route.fulfill(status=200, content_type="text/html", body="<body></body>")
    page.route("https://www.youtube-nocookie.com/**", player_request)
    page.goto(BASE_URL, wait_until="networkidle")
    if locale == "en":
        check_app_manifest(page)
    expect(page.locator(".loom-opening")).to_have_count(0)
    expect(page.locator(".market-hero-copy")).to_have_css("animation-name", "none")
    if locale == "ar":
        page.locator('form[action="/language"] button').click()
        expect(page.locator("html")).to_have_attribute("dir", "rtl")
    else:
        expect(page.locator("html")).to_have_attribute("dir", "ltr")
    # The campaign and the renderer are separate views with independent costs.
    expect(page.locator(".study-photo")).to_have_count(4)
    expect(page.locator(".product-media")).to_have_count(0)
    assert not page.evaluate("performance.getEntriesByType('resource').some(r => /youtube|ytimg|warp.png|weave.js/.test(r.name))")
    for width in VIEWPORTS:
        page.set_viewport_size({"width": width, "height": 900})
        assert_no_horizontal_overflow(page, width, locale)
        if width in (390, 768, 1440):
            page.screenshot(path=EVIDENCE / f"collection-{locale}-{width}.png", full_page=True, animations="disabled")
    trigger = page.locator(".film-link")
    dialog = page.locator("#film")
    frame = dialog.locator("iframe")
    assert embeds == []
    expect(frame).to_have_count(0)
    expect(trigger).to_have_attribute("href", "https://youtu.be/mcwgCpbtslc")
    for width, height in [(1440, 900), (320, 700), (844, 390)]:
        page.set_viewport_size({"width": width, "height": height})
        with page.expect_response("https://www.youtube-nocookie.com/**"):
            trigger.press("Enter")
        expect(dialog).to_be_visible()
        expect(dialog.locator("button")).to_be_focused()
        expect(dialog.locator("a")).to_have_attribute("href", "https://youtu.be/mcwgCpbtslc")
        expect(frame).to_be_visible()
        assert embeds[-1] == f"https://www.youtube-nocookie.com/embed/mcwgCpbtslc?autoplay=1&playsinline=1&hl={locale}"
        assert frame.evaluate("el => el.allowFullscreen && el.referrerPolicy === 'strict-origin'")
        bounds = frame.bounding_box()
        assert bounds["width"] > min(width * .85, 450) and bounds["height"] >= 150, bounds
        assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth && el.scrollHeight <= el.clientHeight")
        if width == 320:
            dialog.locator("button").click()
        else:
            page.keyboard.press("Escape")
        expect(trigger).to_be_focused()
        expect(frame).to_have_count(0)
    assert len(embeds) == 3
    page.set_viewport_size({"width": 1440, "height": 900})
    page.locator("#sample-mode").click()
    expect(page.locator("#sample-mode")).to_have_attribute("aria-pressed", "true")
    for width in VIEWPORTS:
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(100)
        assert_no_horizontal_overflow(page, width, locale)
        # Check reusable media, its frame, and whichever real image/canvas has rendered.
        expect(page.locator(".product-media")).to_have_count(4)
        page.wait_for_function("""() => [...document.querySelectorAll('.product-media-frame')].every(frame => frame.querySelector('canvas'))""", timeout=20000)
        for index, result in enumerate(media_bounds(page)):
            assert result["inner"] and result["art"], f"{locale} {width}px media {index} missing frame/art: {result}"
            assert result["insideFrame"], f"{locale} {width}px art escapes its frame, media {index}: {result}"
            assert result["insideOuter"], f"{locale} {width}px frame/art escapes media bounds, media {index}: {result}"
        heritage = page.locator(".market-story").bounding_box()
        for card in page.locator(".market-product").all():
            artwork = card.locator(".product-media-frame canvas").bounding_box()
            metadata = card.locator(".market-product-info").bounding_box()
            bounds = card.bounding_box()
            assert artwork and metadata and bounds and heritage
            assert metadata["width"] <= bounds["width"] + 1, (locale, width, metadata)
            assert artwork["y"] + artwork["height"] <= metadata["y"] + 1, (locale, width, artwork, metadata)
            assert artwork["y"] + artwork["height"] <= heritage["y"] + 1, (locale, width, artwork, heritage)
        if width in (390, 1440):
            page.screenshot(path=EVIDENCE / f"{locale}-{width}.png", full_page=True, animations="disabled")
            page.screenshot(path=EVIDENCE / f"{locale}-{width}-viewport.png", animations="disabled")
    for index, key in enumerate(("scarf", "pillow", "dress", "bookmark")):
        product = page.locator(".market-product").nth(index)
        product.locator(".study" if index % 2 == 0 else "strong").click()
        page.wait_for_url(f"**/studio?product={key}")
        expect(page.locator("#product-picker [aria-pressed=true]")).to_have_attribute("data-product", key)
        expect(page.locator("#weave canvas").first).to_be_visible(timeout=15000)
        expect(page.locator("html")).to_have_attribute("lang", locale)
        page.go_back()
        expect(page.locator(".market-product")).to_have_count(4)
    assert not errors, f"{locale} browser errors: {errors}"
    page.close()


def check_fallback(browser):
    page=browser.new_page(viewport={"width":390,"height":844},reduced_motion="reduce")
    errors = []
    page.on("pageerror",lambda error: errors.append(str(error)))
    # Fail the scarf warp while keeping its reference photograph available.
    page.route("**/scarf-warp.png*", lambda route: route.abort())
    page.goto(BASE_URL,wait_until="networkidle")
    page.locator("#sample-mode").click()
    frame = page.locator('[data-weave="shop-scarf"]')
    expect(frame.locator("[role=status]")).to_contain_text("Showing the reference image.")
    assert frame.locator("img").evaluate("img => img.complete && img.naturalWidth > 0")
    assert frame.locator("canvas").count() == 0
    scarf = media_bounds(page)[0]
    assert scarf["insideFrame"] and scarf["insideOuter"], scarf
    page.screenshot(path=EVIDENCE / "fallback-en.png",full_page=True,animations="disabled")
    page.route("**/scarf-sample.webp*", lambda route: route.abort())
    page.reload(wait_until="networkidle")
    page.locator("#sample-mode").click()
    expect(frame.locator(".product-media-unavailable")).to_have_text("Preview unavailable")
    assert_no_horizontal_overflow(page, 390, "en")
    assert not errors, errors
    page.close()


def run():
    EVIDENCE.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as playwright:
        executable=os.environ.get("CHROMIUM_PATH")
        engine = os.environ.get("SADU_BROWSER", "chromium")
        browser = getattr(playwright, engine).launch(executable_path=executable if engine == "chromium" else None)
        check_opening(browser)
        for locale in LOCALES:
            check_locale(browser,locale)
        check_fallback(browser)
        browser.close()
    print(f"Storefront media bounds passed for EN/AR at {VIEWPORTS}; fallback passed. Evidence: {EVIDENCE}")


if __name__ == "__main__":
    run()
