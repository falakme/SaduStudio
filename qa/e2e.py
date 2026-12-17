"""Defensive Playwright journey checks for Sadu Studio's demo workflow."""

from __future__ import annotations

import argparse
import os
import secrets
import sqlite3
import tempfile
import threading
import sys
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import Page, expect, sync_playwright
from studio_flow import advance_to_lettering, review_design

from auth import PASSWORD, register, sign_in_as_admin

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "--base-url",
    default=os.environ.get("SADU_BASE_URL", "http://127.0.0.1:3000"),
)
parser.add_argument(
    "--output",
    default=os.environ.get("SADU_E2E_OUTPUT", "qa/output"),
)
args = parser.parse_args()
BASE = args.base_url.rstrip("/")
OUT = Path(args.output).resolve()
OUT.mkdir(parents=True, exist_ok=True)


def screenshot(page: Page, name: str) -> None:
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=True)


def switch_role(page: Page, role: str) -> None:
    page.locator(".role-menu summary").click()
    page.locator(f'.role-menu form[action="/view/{role}"] button').click()
    page.wait_for_load_state("domcontentloaded")


def select_maker(page: Page, maker_id: str) -> None:
    switch_role(page, "maker")
    page.locator(".weaver-demo-switch summary").click()
    page.locator(
        f'.weaver-demo-switch input[name="maker"][value="{maker_id}"] + button'
    ).click()
    page.wait_for_load_state("domcontentloaded")


def find_offer(page: Page, order_id: str) -> str:
    """Find and open the maker profile that currently holds this offer."""
    for maker_id in page.locator('.weaver-demo-switch input[name="maker"]').evaluate_all("els => els.map(el => el.value)"):
        page.locator(".weaver-demo-switch summary").click()
        page.locator(f'.weaver-demo-switch input[value="{maker_id}"] + button').click()
        page.wait_for_load_state("domcontentloaded")
        if page.locator(f'a[href="/orders/{order_id}"]').count():
            page.locator(f'a[href="/orders/{order_id}"]').first.click()
            page.wait_for_load_state("domcontentloaded")
            return maker_id
    raise AssertionError("No maker profile has the commission offer")


def order_link(page: Page, order_id: str) -> None:
    page.locator(f'a[href="/orders/{order_id}"]').first.click()
    page.wait_for_load_state("domcontentloaded")


def assert_mobile_and_localized(browser) -> None:
    context = browser.new_context(viewport={"width": 390, "height": 844})
    page = context.new_page()
    page.set_default_timeout(8000)
    page.goto(f"{BASE}/studio?product=bookmark")
    page.wait_for_load_state("domcontentloaded")
    assert page.locator('#product-picker button[data-product]').count() == 4
    overflow = page.evaluate(
        "document.documentElement.scrollWidth > window.innerWidth"
    )
    assert not overflow, "Studio must not overflow at 390px"
    screenshot(page, "mobile-studio")
    page.locator('form[action="/language"] button').click()
    page.wait_for_load_state("domcontentloaded")
    assert page.locator("html").get_attribute("lang") == "ar"
    assert page.locator("html").get_attribute("dir") == "rtl"
    screenshot(page, "mobile-studio-arabic")
    context.close()


def check_account_persistence(browser) -> None:
    page = browser.new_page()
    page.goto(f"{BASE}/orders")
    page.wait_for_url(lambda url: "/sign-in?next=" in url)
    email = register(page, BASE, "/studio?product=pillow")
    advance_to_lettering(page)
    page.locator("#inscription").fill("Liwa Draft")
    expect(page.locator("#save-status")).to_contain_text("Draft autosaved")
    page.get_by_role("link", name="My orders").click()
    expect(page.get_by_role("region", name="Drafts").get_by_text("Pillow")).to_be_visible()
    page.get_by_role("link", name="Account").click()
    page.get_by_role("button", name="Sign out").click()
    page.wait_for_url("**/sign-in")
    page.close()

    new_browser = browser.new_page()
    new_browser.goto(f"{BASE}/sign-in")
    new_browser.locator("#account-email").fill(email)
    new_browser.locator("#account-password").fill(PASSWORD)
    new_browser.locator(".auth-form button").click()
    new_browser.wait_for_url("**/account")
    new_browser.get_by_role("link", name="My orders").click()
    new_browser.get_by_role("region", name="Drafts").get_by_role("link", name="Pillow Continue").click()
    expect(new_browser.locator("#inscription")).to_have_value("Liwa Draft")
    new_browser.get_by_role("button", name="Save design").click()
    expect(new_browser.locator("#save-dialog")).to_be_visible()
    new_browser.close()


def check_weaver_account(browser) -> None:
    page = browser.new_page(viewport={"width": 320, "height": 780})
    email = register(page, BASE, "/account", role="Weaver")
    menu = page.get_by_role("navigation", name="Account sections")
    expect(menu).to_be_visible()
    expect(page.locator(".settings-content")).to_be_hidden()
    assert menu.evaluate("nav => nav.scrollWidth <= nav.clientWidth")
    menu.get_by_role("link", name="Your details").click()
    expect(menu).to_be_hidden()
    expect(page.get_by_label("Email")).to_have_value(email)
    expect(page.get_by_text("Account type · Weaver")).to_be_visible()
    page.get_by_role("link", name="Account settings").click()
    menu.get_by_role("link", name="Payout settings").click()
    expect(page.get_by_role("heading", name="Payout settings")).to_be_visible()
    page.go_back()
    expect(menu).to_be_visible()
    page.get_by_role("button", name="Sign out").click()
    page.wait_for_url("**/sign-in")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    page.locator("#account-email").fill(email)
    page.locator("#account-password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.wait_for_url("**/maker")
    expect(page.get_by_role("heading", name="Welcome, Hana")).to_be_visible()
    assert page.request.get(f"{BASE}/operator").status == 403
    page.close()


def check_guest_request(browser) -> None:
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{BASE}/studio?product=pillow")
    advance_to_lettering(page)
    page.locator("#lettering-none").check()
    review_design(page)
    expect(page.locator("#request-personalization")).to_have_text("None")
    page.get_by_role("button", name="Request this commission").click()
    page.wait_for_url(lambda url: "/register?next=" in url)
    page.locator("#account-name").fill("Hana")
    page.locator("#account-email").fill(f"{uuid4().hex}@example.test")
    page.locator("#account-password").fill(PASSWORD)
    page.get_by_role("button", name="Create account", exact=True).click()
    page.wait_for_url(lambda url: "/studio?" in url and "review=1" in url)
    expect(page.locator("#request-dialog")).to_be_visible()
    expect(page.locator("#request-personalization")).to_have_text("None")
    page.get_by_role("button", name="Request this commission").click()
    page.wait_for_url("**/orders/**")
    assert not errors, errors
    page.close()


@contextmanager
def legacy_fixture():
    """Run migrated orders only on a separate loopback server and temporary DB."""
    from werkzeug.serving import make_server
    from unittest.mock import patch

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
        "SADU_DATA_DIR": folder, "SADU_OPERATIONS_PASSWORD": secrets.token_urlsafe(32),
        "SADU_PUBLIC_ORIGIN": "", "OPENAI_API_KEY": "",
    }):
        import app as web
        assert web.db_path.parent == Path(folder)
        with make_server("127.0.0.1", 0, web.app, threaded=True) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                yield f"http://127.0.0.1:{server.server_port}", web.db_path
            finally:
                server.shutdown()
                thread.join()


def flow(page: Page, label: str, decline: bool, fixture_db: Path) -> None:
    sign_in_as_admin(page, BASE, "/studio")
    page.goto(f"{BASE}/studio?product=bookmark")
    page.wait_for_load_state("domcontentloaded")
    for product in ("bookmark", "scarf", "dress", "pillow"):
        page.locator(f'#product-picker button[data-product="{product}"]').click()
        page.wait_for_timeout(200)
        screenshot(page, f"{label}-{product}")
    page.locator('#product-picker button[data-product="bookmark"]').click()
    advance_to_lettering(page)
    if decline:
        page.get_by_role("button", name="Full band").click()
        page.get_by_role("button", name="Band 2", exact=True).click()
    page.locator("#inscription").fill("Amna")
    screenshot(page, f"{label}-studio-desktop")

    page.locator("#save-design").click()
    page.locator('#save-dialog[open]').wait_for()
    resume_link = page.locator("#resume-link").input_value()
    assert resume_link.startswith(f"{BASE}/resume/")
    page.locator("[data-close]").first.click()
    review_design(page)
    expect(page.locator('#request-dialog')).to_be_visible()
    page.locator("#request-form button[type=submit]").click()
    page.wait_for_url("**/orders/**")
    page.wait_for_load_state("domcontentloaded")
    assert "Bookmark" in page.locator("h1").inner_text()
    assert page.locator(".commission-preview-meta").get_by_text("35 × 165 mm", exact=True).is_visible()
    order_id = page.url.rsplit("/", 1)[-1]
    # New marketplace requests bypass the old Operations review stage.
    # Seed the same historical state as BackendTests' compatibility case.
    with closing(sqlite3.connect(fixture_db)) as db, db:
        db.execute("DELETE FROM offers WHERE order_id=?", (order_id,))
        db.execute("UPDATE orders SET marketplace=0, state='review' WHERE id=?", (order_id,))
    page.reload()
    print(label, "commission created")
    screenshot(page, f"{label}-order-review")

    switch_role(page, "operator")
    order_link(page, order_id)
    page.locator(f'form[action="/orders/{order_id}/review"] input[name="proof"]').check()
    page.locator(f'form[action="/orders/{order_id}/review"] button').click()
    page.wait_for_load_state("domcontentloaded")

    switch_role(page, "maker")
    page.wait_for_url("**/maker")
    maker_id = find_offer(page, order_id)
    offer = page.locator(".weaver-action-panel")
    offer.wait_for(state="visible")
    page.locator("#order-preview canvas").wait_for(state="visible")
    assert page.get_by_text("Your compensation").is_visible()
    assert offer.get_by_text("Please reply by").is_visible()
    if not decline:
        screenshot(page, "maker-offer-desktop")
        page.set_viewport_size({"width": 360, "height": 800})
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        assert offer.evaluate(
            """card => card.getBoundingClientRect().top
                < document.querySelector('.weaver-simple-status').getBoundingClientRect().top"""
        ), "Offer decisions should appear before the timeline on mobile"
        screenshot(page, "maker-offer-mobile")
        page.set_viewport_size({"width": 1440, "height": 1000})
    if decline:
        page.locator(f'form[action="/orders/{order_id}/decline"] button').click()
        page.wait_for_load_state("domcontentloaded")
        screenshot(page, f"{label}-declined")
        switch_role(page, "maker")
        page.wait_for_url("**/maker")
        maker_id = find_offer(page, order_id)
    page.locator(f'form[action="/orders/{order_id}/accept"] button').click()
    page.wait_for_load_state("domcontentloaded")

    switch_role(page, "operator")
    order_link(page, order_id)
    page.locator(f'form[action="/orders/{order_id}/quote"] input[name="item"]').fill("160")
    page.locator(f'form[action="/orders/{order_id}/quote"] button').click()
    page.wait_for_load_state("domcontentloaded")

    switch_role(page, "buyer")
    page.goto(f"{BASE}/orders")
    page.wait_for_load_state("domcontentloaded")
    order_link(page, order_id)
    current_form = page.locator(f'form[action="/orders/{order_id}/assent"]')
    current_quote = current_form.locator('input[name="quote"]').input_value()
    expected_price = "160"

    if decline:
        # Keep the original quote page open while operations issues a replacement.
        stale_form = current_form
        stale_tab = page.context.new_page()
        stale_tab.set_default_timeout(8000)
        stale_tab.goto(f"{BASE}/orders/{order_id}")
        stale_tab.wait_for_load_state("domcontentloaded")
        switch_role(stale_tab, "operator")
        order_link(stale_tab, order_id)
        stale_tab.locator(
            f'form[action="/orders/{order_id}/quote"] input[name="item"]'
        ).fill("175")
        stale_tab.locator(f'form[action="/orders/{order_id}/quote"] button').click()
        stale_tab.wait_for_load_state("domcontentloaded")
        switch_role(stale_tab, "buyer")
        stale_tab.goto(f"{BASE}/orders")
        stale_tab.wait_for_load_state("domcontentloaded")
        order_link(stale_tab, order_id)
        latest_quote = stale_tab.locator(
            f'form[action="/orders/{order_id}/assent"] input[name="quote"]'
        ).input_value()
        assert current_quote != latest_quote
        stale_form.locator('input[name="assent"]').check()
        with page.expect_response(
            lambda response: response.request.method == "POST"
            and response.url.endswith(f"/orders/{order_id}/assent")
        ) as stale_response:
            stale_form.locator("button").click()
        assert stale_response.value.status == 409
        stale_tab.close()
        page.goto(f"{BASE}/orders/{order_id}")
        page.wait_for_load_state("domcontentloaded")
        current_form = page.locator(f'form[action="/orders/{order_id}/assent"]')
        assert current_form.locator('input[name="quote"]').input_value() == latest_quote
        expected_price = "175"

    breakdown = page.locator(".breakdown").inner_text()
    assert expected_price in breakdown, f"current item quote should show {expected_price} AED"
    current_form = page.locator(f'form[action="/orders/{order_id}/assent"]')
    current_form.locator('input[name="assent"]').check()
    current_form.locator("button").click()
    page.wait_for_load_state("domcontentloaded")
    assert "Ready" in page.locator(".pill").first.inner_text()
    screenshot(page, f"{label}-quote-approved")

    select_maker(page, maker_id)
    order_link(page, order_id)
    page.locator(f'a[href="/orders/{order_id}/work-sheet"]').click()
    page.wait_for_load_state("domcontentloaded")
    assert "Bookmark" in page.locator("h1").inner_text()
    assert "Design revision r1" in page.locator(".sheet-head-meta").inner_text()
    assert "35 × 165 mm" in page.locator(".sheet-meta").inner_text()
    if decline:
        band = page.locator(".worksheet-table tbody tr").nth(1).inner_text()
        assert "Amna" in band and "Full band" in page.locator(".sheet-visual .sheet-note").inner_text()
    else:
        assert "Small tag" in page.locator(".sheet-visual .sheet-note").inner_text()
    screenshot(page, f"{label}-worksheet")
    page.pdf(path=str(OUT / f"{label}-worksheet.pdf"), format="A4", print_background=True)
    page.go_back()
    page.wait_for_load_state("domcontentloaded")
    page.locator(f'form[action="/orders/{order_id}/start"] button').click()
    page.wait_for_load_state("domcontentloaded")
    page.locator(f'form[action="/orders/{order_id}/finish"] input[name="attribution"]').check()
    page.locator(f'form[action="/orders/{order_id}/finish"] button').click()
    page.wait_for_load_state("domcontentloaded")

    switch_role(page, "operator")
    order_link(page, order_id)
    if decline:
        page.locator(f'form[action="/orders/{order_id}/rework"] textarea[name="note"]').fill(
            "Repeat the finishing pass."
        )
        page.locator(f'form[action="/orders/{order_id}/rework"] button').click()
        page.wait_for_load_state("domcontentloaded")
        assert "Weaving" in page.locator(".pill").first.inner_text()
        select_maker(page, maker_id)
        order_link(page, order_id)
        page.locator(
            f'form[action="/orders/{order_id}/finish"] input[name="attribution"]'
        ).check()
        page.locator(f'form[action="/orders/{order_id}/finish"] button').click()
        page.wait_for_load_state("domcontentloaded")
        switch_role(page, "operator")
        order_link(page, order_id)

    page.locator(f'form[action="/orders/{order_id}/quality_pass"] input[name="inspection"]').check()
    page.locator(f'form[action="/orders/{order_id}/quality_pass"] button').click()
    page.wait_for_load_state("domcontentloaded")
    record_link = page.locator('a[href^="/verify/"]').first.get_attribute("href")
    token = record_link.split("/")[2]
    page.locator(f'a[href="/verify/{token}"]').click()
    page.wait_for_load_state("domcontentloaded")
    assert "TEXTILE PASSPORT" in page.locator("body").inner_text()
    public_recipe = page.locator("#record-weave").evaluate("node => JSON.parse(node.textContent).recipe")
    assert public_recipe["inscription"] == "" and "inscription_band" not in public_recipe
    record_canvas = page.locator(".record-design .order-preview canvas")
    record_canvas.wait_for(state="visible")
    assert record_canvas.evaluate("""
        canvas => {
            const image = canvas.getBoundingClientRect();
            const frame = canvas.parentElement.getBoundingClientRect();
            return image.top >= frame.top - 1 && image.bottom <= frame.bottom + 1;
        }
    """), "Passport preview should show the full textile"
    screenshot(page, f"{label}-public-record")
    page.go_back()
    page.wait_for_load_state("domcontentloaded")
    page.locator(f'form[action="/orders/{order_id}/dispatch"] button').click()
    page.wait_for_load_state("domcontentloaded")
    page.locator(f'form[action="/orders/{order_id}/deliver"] button').click()
    page.wait_for_load_state("domcontentloaded")
    assert "Delivered" in page.locator(".pill").first.inner_text()
    page.locator(f'form[action="/orders/{order_id}/revoke"] button').click()
    page.wait_for_load_state("domcontentloaded")
    screenshot(page, f"{label}-delivered-revoked")
    page.goto(f"{BASE}/verify/{token}")
    page.wait_for_load_state("domcontentloaded")
    assert "Record withdrawn" in page.locator("body").inner_text()
    print(label, "completed and withdrawn")


with sync_playwright() as playwright:
    launch = {"headless": True, "args": ["--no-sandbox"]}
    if os.environ.get("CHROMIUM_PATH"):
        launch["executable_path"] = os.environ["CHROMIUM_PATH"]
    browser = playwright.chromium.launch(**launch)
    assert_mobile_and_localized(browser)
    check_account_persistence(browser)
    check_weaver_account(browser)
    check_guest_request(browser)
    with legacy_fixture() as (BASE, fixture_db):
        for label, decline in (("ordinary", False), ("decline-rework", True)):
            context = browser.new_context(viewport={"width": 1440, "height": 1000})
            page = context.new_page()
            page.set_default_timeout(8000)
            page.on(
                "console",
                lambda msg: print("console", msg.type, msg.text)
                if msg.type == "error" and "409" not in msg.text
                else None,
            )
            page.on("pageerror", lambda error: print("pageerror", error))
            flow(page, label, decline, fixture_db)
            context.close()
    browser.close()
