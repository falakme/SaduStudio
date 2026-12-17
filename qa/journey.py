"""Run against a disposable local app with CHROMIUM_PATH and SADU_BASE_URL set.

Covers the public collection, stage gates, history, language and saved revisions.
The separate lifecycle_e2e.py exercises request submission through receipt.
"""

import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from auth import register


BASE = os.getenv("SADU_BASE_URL", "http://127.0.0.1:3000").rstrip("/")
OUT = Path(os.getenv("SADU_JOURNEY_OUTPUT", "qa/output/journey"))
STAGES = ("materials", "pattern", "lettering", "review")


def snap(page, name):
    page.evaluate("document.fonts.ready")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
    assert page.evaluate("""() => [...document.querySelectorAll('dialog[open]')]
        .every(el => el.scrollWidth <= el.clientWidth + 1)"""), name
    page.screenshot(path=OUT / f"{name}.png", animations="disabled")


def switch(page, lang):
    page.locator(".lang-btn").click()
    expect(page.locator("html")).to_have_attribute("lang", lang)
    expect(page.locator("html")).to_have_attribute("dir", "rtl" if lang == "ar" else "ltr")


def product(page, key, spec, lang):
    expect(page.locator("#product-picker [aria-pressed=true]")).to_have_attribute("data-product", key)
    expect(page.locator("#product-name")).to_have_text(spec["ar" if lang == "ar" else "name"])
    expect(page.locator("#product-size")).to_have_text(f"{spec['width']} × {spec['length']} mm")
    expect(page.locator("#product-price")).to_contain_text(str(spec["item"] // 100))
    expect(page.locator("#product-days")).to_contain_text("–".join(map(str, spec["days"])))
    expect(page.locator("#weave")).to_have_attribute("aria-busy", "false", timeout=15000)
    expect(page.locator("#weave canvas").first).to_be_visible()
    assert parse_qs(urlsplit(page.url).query)["product"] == [key], page.url


def collection(page, specs, lang):
    for key, spec in specs.items():
        page.goto(BASE)
        expect(page.locator(".market-product")).to_have_count(4)
        card = page.locator(f'.market-product[href$="?product={key}"]')
        card.locator(".study-photo" if key in ("bookmark", "pillow") else "strong").click()
        product(page, key, spec, lang)
        if key == "bookmark":
            # Leave a conflicting draft for subsequent storefront selections.
            page.locator("#colorway-1").click()
            expect(page.locator("#colorway-1")).to_have_attribute("aria-pressed", "true")


def stage(page, current, locked=()):
    expect(page.locator("#request-dialog")).to_be_hidden()
    expect(page.locator("#show-request")).to_be_hidden()
    expect(page.locator("#request-form button[type=submit]")).to_be_hidden()
    expect(page.locator(f"#editor-tab-{current}")).to_have_attribute("aria-selected", "true")
    expect(page.locator(f"#editor-{current}")).to_be_visible()
    expect(page.locator("#product-price")).to_be_visible()
    expect(page.locator("#editor-next")).to_be_visible()
    if page.viewport_size["width"] <= 600:
        expect(page.locator("#editor-next")).to_be_in_viewport(ratio=1)
        assert page.locator("#editor-next").evaluate("""button => {
            const r = button.getBoundingClientRect();
            return button.contains(document.elementFromPoint(r.x+r.width/2,r.bottom-2));
        }"""), "Next action is obscured"
        assert page.locator("#editor-content").evaluate("el => el.scrollHeight === el.clientHeight")

    for name in locked:
        expect(page.locator(f"#editor-tab-{name}")).to_be_disabled()


def review(page, inscription=None):
    expect(page.locator("#request-dialog")).to_be_visible()
    expect(page.locator("#review-preview canvas").first).to_be_visible()
    expect(page.locator("#request-form button[type=submit]")).to_be_enabled()
    expect(page.locator("#request-product")).to_have_text(page.locator("#product-name").inner_text())
    expect(page.locator("#request-total")).to_contain_text(page.locator("#product-price").inner_text())
    expect(page.locator("#review-yarns li")).to_have_count(4)
    details = page.locator("details.review-spec")
    if not details.evaluate("el => el.open"):
        details.locator("summary").click()
    expect(page.locator("#review-bands li").first).to_be_visible()
    if inscription:
        expect(page.locator("#request-personalization")).to_have_text(inscription)
    else:
        expect(page.locator("#request-personalization")).to_have_text(re.compile("None|No lettering|لا |بدون"))


def journey(page, specs, lang, width):
    prefix = f"{lang}-{width}"
    page.goto(BASE + "/studio?product=scarf&step=2&review=1")
    product(page, "scarf", specs["scarf"], lang)
    stage(page, "materials", STAGES[1:])
    snap(page, prefix + "-materials")
    advance = page.locator("#editor-next")
    advance.click()
    stage(page, "pattern", STAGES[2:])
    page.reload()
    stage(page, "pattern", STAGES[2:])
    snap(page, prefix + "-pattern")
    page.go_back()
    stage(page, "materials")
    page.go_forward()
    stage(page, "pattern", STAGES[2:])
    advance.click()
    stage(page, "lettering", ["review"])
    expect(advance).to_contain_text("without lettering" if lang == "en" else "بدون كتابة")
    expect(page.locator("#lettering-none")).not_to_be_checked()
    snap(page, prefix + "-lettering")
    advance.click()
    review(page)
    snap(page, prefix + "-review")

    page.locator('[data-edit-step="0"]').click()
    page.locator("#colorway-1").click()
    stage(page, "materials", ["review"])
    page.locator("#undo").click()
    expect(page.locator("#colorway-1")).to_have_attribute("aria-pressed", "false")
    page.locator("#redo").click()
    expect(page.locator("#colorway-1")).to_have_attribute("aria-pressed", "true")
    advance.click()
    stage(page, "pattern")
    advance.click()
    stage(page, "lettering")
    skip = page.locator("#lettering-none")
    if skip.is_checked():
        skip.uncheck()
    name = "آمنة Ali"
    page.locator("#inscription").fill(name)
    page.locator("#editor-back").click()
    stage(page, "pattern")
    advance.click()
    expect(page.locator("#inscription")).to_have_value(name)
    other = "ar" if lang == "en" else "en"
    switch(page, other)
    stage(page, "lettering")
    expect(page.locator("#inscription")).to_have_value(name)
    advance.click()
    review(page, name)
    expect(page.locator("#request-colorway")).to_contain_text("Indigo" if other == "en" else "نيلي")
    page.locator('[data-edit-step="2"]').click()
    page.locator("#flat-mode").click()
    page.locator("#save-design").click()
    expect(page.locator("#save-dialog")).to_be_visible()
    link = page.locator("#resume-link").input_value()
    assert urlsplit(link).path.startswith("/resume/") and "r" in parse_qs(urlsplit(link).query)
    page.keyboard.press("Escape")
    page.reload()
    expect(page.locator("#flat-mode")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#inscription")).to_have_value(name)
    page.locator("#inscription").fill("Leila")
    page.goto(link)
    expect(page.locator("#inscription")).to_have_value(name)
    expect(page.locator("#product-picker [aria-pressed=true]")).to_have_attribute("data-product", "scarf")


def main():
    if urlsplit(BASE).hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Use a disposable local app")
    OUT.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        for lang, width in (("en", 1440), ("ar", 390)):
            page = browser.new_page(viewport={"width": width, "height": 880}, reduced_motion="reduce",
                                    is_mobile=width < 600, has_touch=width < 600)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_default_timeout(8000)
            try:
                specs = page.request.get(BASE + "/api/catalogue").json()["products"]
                register(page, BASE)
                if lang == "ar":
                    switch(page, lang)
                collection(page, specs, lang)
                journey(page, specs, lang, width)
                assert not errors, errors
                print(f"PASS {lang}, {width}px", flush=True)
            except Exception:
                page.screenshot(path=OUT / f"failure-{lang}.png")
                print(f"Failed at {lang} {width}px", errors)
                raise
            finally:
                page.context.close()
        browser.close()


if __name__ == "__main__":
    main()
