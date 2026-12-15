"""Exercise marketplace decline and revision using two independent weaver sessions."""
import os
from playwright.sync_api import sync_playwright, expect
from studio_flow import advance_to_lettering, review_design
from auth import register

base = os.environ.get("SADU_BASE_URL", "http://127.0.0.1:3000")


def submit(page):
    review_design(page)
    page.locator("#request-form button[type=submit]").click()
    page.wait_for_url("**/orders/**")


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
    buyer, first, second = [browser.new_page(reduced_motion="reduce") for _ in range(3)]
    for maker in (first, second):
        register(maker, base, role="Weaver")
    register(buyer, base, "/studio?product=bookmark")
    advance_to_lettering(buyer)
    buyer.locator("#inscription").fill("Liwa")
    buyer.locator("#save-design").click()
    expect(buyer.locator("#save-dialog")).to_be_visible()
    link = buyer.locator("#resume-link").input_value()
    buyer.keyboard.press("Escape")
    submit(buyer)
    order = buyer.url
    first.goto(order)
    first.locator('form[action$="/decline"] button').click()
    first.wait_for_url("**/maker")
    second.goto(order)
    second.locator(".weaver-revision summary").click()
    second.locator(".weaver-revision textarea").fill("Please shorten the wording")
    second.locator(".weaver-revision button").click()
    second.wait_for_url("**/maker")
    buyer.reload()
    expect(buyer.locator(".commission-next")).to_contain_text("Please shorten the wording")
    buyer.get_by_role("link", name="Revise this design").click()
    advance_to_lettering(buyer)
    buyer.locator("#inscription").fill("LW")
    submit(buyer)
    assert buyer.url == order
    expect(buyer.locator(".commission-revision")).to_contain_text("r2")
    guest = browser.new_page()
    guest.goto(link)
    expect(guest.locator("#inscription")).to_have_value("Liwa")
    browser.close()
print("Decline, requested revision, resubmission and original resume link passed.")
