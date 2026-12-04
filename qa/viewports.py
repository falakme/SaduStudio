"""Check the Studio layout and mobile review flow in Chromium."""
import argparse
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


SIZES = [(320, 720), (390, 844), (430, 900), (768, 1024),
         (1440, 900), (1920, 1080), (844, 390)]
PRODUCTS = ("bookmark", "scarf", "dress", "pillow")


def check_workbench(page, evidence, name):
    for width in (320, 390, 1440):
        page.set_viewport_size({"width": width, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth") <= width, (name, width)
    page.set_viewport_size({"width": 390, "height": 844})
    page.screenshot(path=evidence / f"{name}-390.png", full_page=True)


def run(base_url, evidence):
    evidence.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        executable = os.environ.get("CHROMIUM_PATH")
        browser = playwright.chromium.launch(executable_path=executable)
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        page.goto(base_url, wait_until="networkidle")
        expect(page.locator("a[href='/studio'].primary")).to_be_visible()
        page.screenshot(path=evidence / "home-en.png", full_page=True)
        page.goto(base_url + "/studio", wait_until="networkidle")

        for locale in ("en", "ar"):
            if locale == "ar":
                page.locator('form[action="/language"] button').click()
                expect(page.locator("html")).to_have_attribute("dir", "rtl")
            page.set_viewport_size({"width": 1440, "height": 1000})
            for product in PRODUCTS:
                picker = page.locator(f"[data-product='{product}']")
                picker.click()
                expect(picker).to_have_attribute("aria-pressed", "true")
                expect(page.locator("#weave canvas").first).to_be_visible()
                page.wait_for_load_state("networkidle")
                if locale == "en":
                    page.screenshot(path=evidence / f"studio-{product}-en.png", full_page=True)

            for width, height in SIZES:
                page.set_viewport_size({"width": width, "height": height})
                assert page.evaluate("document.documentElement.scrollWidth") <= width, (locale, width)
                expect(page.locator("#show-request")).to_be_enabled()
                if width in {390, 1440}:
                    page.screenshot(path=evidence / f"studio-{locale}-{width}.png", full_page=True)

        page.set_viewport_size({"width": 390, "height": 844})
        page.locator("[data-product='bookmark']").click()
        page.locator("details").filter(has=page.locator("#inscription")).locator("summary").click()
        page.locator("#inscription").fill("آمنة Ali")
        compare = page.locator("#compare-mode")
        compare.click()
        expect(compare).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#preview-state")).to_be_visible()
        compare.click()
        expect(compare).to_have_attribute("aria-pressed", "false")
        expect(page.locator("#inscription")).to_have_value("آمنة Ali")
        page.locator("#show-request").click()
        expect(page.locator("#request-dialog")).to_be_visible()
        expect(page.locator("#request-dialog")).to_contain_text("آمنة Ali")
        page.screenshot(path=evidence / "mobile-review-ar.png")
        page.locator("#request-form button").click()
        page.wait_for_url("**/orders/**")
        expect(page.locator("html")).to_have_attribute("dir", "rtl")
        expect(page.locator("h1")).to_contain_text("علامة كتاب")
        page.locator('form[action="/view/operator"] button').click()
        page.wait_for_url("**/operator")
        check_workbench(page, evidence, "operator-ar")
        page.locator('form[action="/view/maker"] button').first.click()
        page.wait_for_url("**/maker")
        check_workbench(page, evidence, "maker-ar")
        assert not errors, errors

    print("Four products rendered in English and Arabic at desktop. Both locales passed seven viewport checks. Arabic mobile commission submitted.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:3000")
    parser.add_argument("--output", type=Path, default=Path("qa/output"))
    args = parser.parse_args()
    run(args.base_url.rstrip("/"), args.output)
