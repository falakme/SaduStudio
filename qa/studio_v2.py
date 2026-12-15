"""Run with SADU_BASE_URL pointed at an isolated local test instance."""

import os

from playwright.sync_api import expect, sync_playwright


def check_language_and_review(page):
    base = os.environ.get("SADU_BASE_URL", "http://127.0.0.1:3000")
    page.goto(base + "/studio?product=scarf")
    page.locator('[data-product="bookmark"]').click()
    page.locator("#colorway-2").click()
    page.locator("#mock-mode").click()
    page.locator("#editor-tab-lettering").click()
    page.locator("#inscription").fill("Liwa ليوا")
    page.locator('form[action="/language"] button').click()
    expect(page.locator("html")).to_have_attribute("dir", "rtl")
    expect(page.locator("#inscription")).to_have_value("Liwa ليوا")
    expect(page.locator("#editor-tab-lettering")).to_have_attribute("aria-selected", "true")
    for selector in ('[data-product="bookmark"]', "#mock-mode", "#colorway-2"):
        expect(page.locator(selector)).to_have_attribute("aria-pressed", "true")
    stage = page.locator("#weave")
    stage.press("+")
    expect(page.locator("#zoom-level")).to_have_text("150%")
    stage.press("ArrowRight")
    stage.press("0")
    expect(page.locator("#zoom-level")).to_have_text("100%")
    page.locator("#show-request").click()
    expect(page.locator("#request-personalization")).to_have_text("Liwa ليوا")
    expect(page.locator("#review-preview canvas")).to_be_visible()
    page.locator(".review-spec summary").click()
    expect(page.locator("#review-yarns li").first).to_be_visible()
    expect(page.locator("#review-bands canvas").first).to_be_visible()
    for width in (1440, 768, 390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        assert page.locator("#request-dialog").evaluate("el => el.scrollWidth <= el.clientWidth"), width


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        check_language_and_review(browser.new_page())
        browser.close()
    print("Studio language switch, keyboard zoom and commission review passed.")
