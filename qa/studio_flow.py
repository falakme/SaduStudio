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


def choose_textile(page, product):
    expect(page.locator("#product-picker")).to_have_count(0)
    page.locator("#choose-textile").click()
    card = page.locator(f'.market-product[data-product="{product}"]')
    expect(card).to_have_attribute("href", f"/studio?product={product}")
    card.click()
    page.wait_for_url(f"**/studio?product={product}")
    expect(page.locator("#product-name")).to_have_attribute("data-studio-product", product)
    expect(page.locator("#weave")).to_have_attribute("aria-busy", "false")
