"""Actions shared by the Studio's Chromium journeys (English and Arabic)."""
from playwright.sync_api import expect


def advance_to_lettering(page):
    for stage in ("materials", "pattern"):
        expect(page.locator(f"#editor-tab-{stage}")).to_have_attribute("aria-selected", "true")
        expect(page.locator("#product-price")).to_be_visible()
        expect(page.locator("#product-days")).to_be_visible()
        expect(page.locator("#request-form button[type=submit]")).to_be_hidden()
        page.locator("#editor-next").click()
    expect(page.locator("#editor-tab-lettering")).to_have_attribute("aria-selected", "true")
    expect(page.locator("#product-price")).to_be_visible()
    expect(page.locator("#product-days")).to_be_visible()


def review_design(page):
    price = page.locator("#product-price").text_content()
    expect(page.locator("#request-form button[type=submit]")).to_be_hidden()
    page.locator("#editor-next").click()
    expect(page.locator("#request-dialog")).to_be_visible()
    expect(page.locator("#editor-tab-review")).to_have_attribute("aria-current", "step")
    expect(page.locator("#request-form button[type=submit]")).to_be_visible()
    expect(page.locator("#request-estimate")).to_have_text(price)
    expect(page.locator("#request-product")).to_have_text(page.locator("#product-name").text_content())
    expect(page.locator("#request-size")).to_have_text(page.locator("#product-size").text_content())
