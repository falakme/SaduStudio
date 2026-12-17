"""Run with SADU_BASE_URL pointed at an isolated local test instance."""

import os

from playwright.sync_api import expect, sync_playwright
from studio_flow import advance_to_lettering, choose_textile, review_design


def check_language_and_review(page):
    base = os.environ.get("SADU_BASE_URL", "http://127.0.0.1:3000")
    # Current view must also survive reloads when storage access is restricted.
    page.add_init_script("""Object.defineProperty(window, 'localStorage', {
        get() { throw new DOMException('Denied', 'SecurityError'); }
    })""")
    page.goto(base + "/studio?product=scarf")
    samples = page.locator("#colorways canvas")
    expect(samples).to_have_count(3)
    assert samples.evaluate_all("tiles => new Set(tiles.map(tile => tile.toDataURL())).size") == 3
    page.locator("#flat-mode").click()
    page.reload()
    expect(page.locator("#flat-mode")).to_have_attribute("aria-pressed", "true")
    page.locator("#model-mode").click()
    choose_textile(page, "pillow")
    expect(page.locator("#flat-mode")).to_have_attribute("aria-pressed", "true")
    choose_textile(page, "dress")
    expect(page.locator("#model-mode")).to_have_attribute("aria-pressed", "true")
    page.locator("#mock-mode").click()
    choose_textile(page, "bookmark")
    expect(page.locator("#mock-mode")).to_have_attribute("aria-pressed", "true")
    page.locator("#colorway-2").click()
    expect(page.locator("#mock-mode")).to_have_attribute("aria-pressed", "true")
    advance_to_lettering(page)
    name = page.locator("#inscription")
    for invalid in ("A" * 17, "م" * 12, "Amna!"):
        name.fill(invalid)
        expect(name).to_have_attribute("aria-invalid", "true")
        expect(page.locator("#letter-error")).to_be_visible()
    page.locator("#editor-next").click()
    expect(name).to_be_focused()
    expect(page.locator("#request-dialog")).to_be_hidden()
    name.fill("A" * 17)
    page.locator("#lettering-full-band").click()
    expect(page.locator("#letter-count")).to_have_text("17 / 32")
    expect(name).to_have_attribute("aria-invalid", "false")
    page.locator("#lettering-tag").click()
    name.fill("آمِنة")
    expect(page.locator("#letter-count")).to_have_text("4 / 16")
    expect(page.locator("#letter-error")).to_be_hidden()
    name.fill("Liwa ليوا")
    page.locator("#lettering-none").check()
    expect(page.locator("#inscription")).to_have_value("")
    page.locator("#lettering-none").uncheck()
    expect(page.locator("#inscription")).to_have_value("Liwa ليوا")
    page.locator('form[action="/language"] button').click()
    expect(page.locator("html")).to_have_attribute("dir", "rtl")
    expect(page.locator("#inscription")).to_have_value("Liwa ليوا")
    expect(page.locator("#editor-lettering")).to_be_visible()
    expect(page.locator("#product-name")).to_have_attribute("data-studio-product", "bookmark")
    for selector in ("#mock-mode", "#colorway-2"):
        expect(page.locator(selector)).to_have_attribute("aria-pressed", "true")
    stage = page.locator("#weave")
    stage.press("+")
    expect(page.locator("#zoom-level")).to_have_text("150%")
    stage.press("ArrowRight")
    stage.press("0")
    expect(page.locator("#zoom-level")).to_have_text("100%")
    review_design(page)
    expect(page.locator("#request-personalization")).to_have_text("Liwa ليوا")
    expect(page.locator("#weave canvas")).to_be_visible()
    expect(page.locator("#mock-mode")).to_have_attribute("aria-pressed", "true")
    disclosure = page.locator(".review-spec summary")
    expect(page.locator("#review-yarns li").first).to_be_visible()
    expect(page.locator("#review-bands li").first).to_be_hidden()
    disclosure.click()
    expect(page.locator("#review-yarns li").first).to_be_visible()
    expect(page.locator("#review-bands canvas").first).to_be_visible()
    page.locator('[data-edit-step="2"]').click()
    expect(page.locator("#inscription")).to_have_value("Liwa ليوا")
    page.locator("#inscription").fill("Liwa")
    expect(page.locator("#request-form button[type=submit]")).to_be_hidden()
    review_design(page)
    expect(page.locator("#request-personalization")).to_have_text("Liwa")
    for width in (1440, 768, 390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        assert page.locator("#request-dialog").evaluate("el => el.scrollWidth <= el.clientWidth"), width


def check_camera(browser):
    base = os.environ.get("SADU_BASE_URL", "http://127.0.0.1:3000")
    for width, motion in [(1440, "no-preference"), (390, "reduce")]:
        page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion=motion)
        page.goto(base + "/studio?product=dress", wait_until="networkidle")
        expect(page.locator("#weave")).to_have_attribute("aria-busy", "false")
        page.evaluate("""() => {
          window.moves = 0;
          new MutationObserver(records => {
            for (const record of records) for (const el of record.addedNodes)
              if (el.classList?.contains('camera-frame')) window.moves++;
          }).observe(document.querySelector('#weave'), {childList:true});
        }""")
        for outer, inner in [(".preview-surface", ".preview-zoom"), ("#band-selectors", ".band-tab"),
                             (".lettering-placement", ".placement-sample")]:
            delta = page.locator(outer).first.evaluate("""(el, selector) => {
                const child = el.querySelector(selector);
                const r = node => parseFloat(getComputedStyle(node).borderTopRightRadius);
                return r(el) - r(child) - (child.getBoundingClientRect().top - el.getBoundingClientRect().top);
            }""", inner)
            assert abs(delta) < 1, (width, outer, delta)
        gap = page.locator("#editor-content").evaluate("el => parseFloat(getComputedStyle(el).rowGap)")
        assert gap >= 200 if width > 900 else gap < 90
        for section, level in [("lettering", "600%"), ("materials", "100%")]:
            page.locator("#editor-" + section).evaluate("el => el.scrollIntoView({behavior:'instant'})")
            expect(page.locator("#zoom-level")).to_have_text(level)
            expect(page.locator("#weave")).to_have_attribute("aria-busy", "false")
            expect(page.locator(".camera-frame")).to_have_count(0)
        assert page.evaluate("window.moves") == (0 if motion == "reduce" else 2)
        if width > 900:
            page.locator(".studio-index a").nth(1).click()
            expect(page.locator("#mock-mode")).to_have_attribute("aria-pressed", "true")
            assert page.locator(".preview-surface").bounding_box()["y"] >= page.locator(".atelier-mast").bounding_box()["height"]
            page.locator(".studio-index a").first.click()
            expect(page.locator("#model-mode")).to_have_attribute("aria-pressed", "true")
        page.close()


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        check_language_and_review(browser.new_page())
        check_camera(browser)
        browser.close()
    print("Studio language switch, keyboard zoom and commission review passed.")
