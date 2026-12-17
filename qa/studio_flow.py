"""Actions shared by the Studio's Chromium journeys (English and Arabic)."""
from playwright.sync_api import expect


def advance_to_lettering(page):
    expect(page.locator(".studio-workflow")).to_have_count(0)
    for name in ("materials","pattern","lettering"):
        panel = page.locator("#editor-" + name)
        expect(panel).to_be_visible()
        panel.evaluate("el => el.scrollIntoView({block:'start'})")
        expect(panel.locator("h3")).to_be_in_viewport()
        expect(page.locator("#weave")).to_be_in_viewport()
        expect(page.locator("#request-form button[type=submit]")).to_be_hidden()


def review_design(page):
    price = page.locator("#product-price").text_content()
    expect(page.locator("#request-form button[type=submit]")).to_be_hidden()
    page.locator("#editor-next").click()
    expect(page.locator("#request-dialog")).to_be_visible()
    expect(page.locator("#review-title")).to_be_in_viewport()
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
