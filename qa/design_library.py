"""Exercise owner-scoped library confirmation, persistence and bulk actions."""
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from auth import register


base = os.environ.get("SADU_BASE_URL", "http://127.0.0.1:3000")
output = os.environ.get("SADU_LIBRARY_OUTPUT")
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
    page = browser.new_page(reduced_motion="reduce", viewport={"width": 390, "height": 844})
    register(page, base)
    token = page.locator(".settings-form [name=csrf]").first.input_value()
    headers = {"X-CSRF-Token": token}
    for product in ("bookmark", "scarf"):
        page.goto(f"{base}/studio?product={product}")
        recipe = page.evaluate('JSON.parse(document.querySelector("#studio-data").textContent).recipe')
        for api in ("designs", "drafts"):
            res = page.request.post(f"{base}/api/{api}", data={"recipe": recipe}, headers=headers)
            assert res.ok, res.status
    page.goto(f"{base}/orders#designs")
    expect(page.locator(".library-row")).to_have_count(4)
    for locale, width in (("en", 390), ("ar", 390), ("ar", 1280)):
        page.set_viewport_size({"width": width, "height": 844})
        if page.locator("html").get_attribute("lang") != locale:
            page.locator(".lang-btn").click()
            expect(page.locator("html")).to_have_attribute("lang", locale)
        page.locator("#designs").scroll_into_view_if_needed()
        expect(page.locator(".library-row canvas")).to_have_count(4)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if output:
            page.screenshot(path=Path(output) / f"library-{locale}-{width}.png")
        page.locator(".library-clear").first.click()
        expect(page.locator(".library-confirm")).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator(".library-confirm")).to_be_hidden()
        expect(page.locator(".library-row")).to_have_count(4)
    for kind in ("saved", "drafts"):
        for action, remaining in (("delete", 1), ("clear", 0)):
            page.locator(f".library-{action}[data-kind={kind}]").first.click()
            page.locator(".library-confirm [name=confirm]").click()
            expect(page.locator(f".library-delete[data-kind={kind}]")).to_have_count(remaining)
    page.reload()
    expect(page.locator(".library-row")).to_have_count(0)
    browser.close()
print("Library confirmations, cancellations, individual and bulk deletion passed.")
