"""Browser acceptance path for a customer order without Operations intervention.

Run against a fresh local Flask app with a disposable SADU_DATA_DIR. Example:

  SADU_BASE_URL=http://127.0.0.1:3118 CHROMIUM_PATH=/usr/bin/chromium \
    python qa/lifecycle_e2e.py --route uae --output qa/lifecycle-output

Run again with ``--route pickup`` to exercise local collection.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
from auth import register

from PIL import Image
from playwright.sync_api import expect, sync_playwright
from studio_flow import advance_to_lettering, review_design


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--route", choices=("uae", "pickup"), default="uae")
parser.add_argument("--base-url", default=os.environ.get("SADU_BASE_URL", "http://127.0.0.1:3000"))
parser.add_argument("--output", default=os.environ.get("SADU_E2E_OUTPUT", "qa/lifecycle-output"))
parser.add_argument("--matrix", action="store_true", help="Capture persistent workflow pages at three widths in both languages")
args = parser.parse_args()
BASE = args.base_url.rstrip("/")
OUT = Path(args.output).resolve()
OUT.mkdir(parents=True, exist_ok=True)


def snap(page, name):
    page.screenshot(path=str(OUT / f"{args.route}-{name}.png"), full_page=True, animations="disabled")


    if not args.matrix or name in ("request", "complete-ar"):
        return
    # Use another tab so an inspection zoom, typed draft or the original
    # checkout error isn't lost as we navigate between localized pages.
    review = page.context.new_page()
    review.emulate_media(reduced_motion="reduce")
    review.goto(page.url)
    switch = ".record-language" if name == "passport" else ".lang-btn"
    for locale in ("en", "ar"):
        if locale == "ar":
            review.locator(switch).click()
            expect(review.locator("html")).to_have_attribute("lang", "ar")
        review.evaluate("document.fonts.ready")
        for width in (390, 768, 1440):
            review.set_viewport_size({"width":width, "height":900})
            assert review.evaluate("document.documentElement.scrollWidth <= innerWidth"), (name, locale, width)
            if name == "inspection":
                image = review.locator(".loom-photo img")
                image.scroll_into_view_if_needed()
                image.evaluate("img => img.decode()")
                expect(image).to_be_visible()
                expect(review.locator(".loom-reference canvas")).to_be_visible()
            review.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done())))")
            review.screenshot(path=OUT / f"{name}-{locale}-{width}.png", full_page=True, animations="disabled")
    review.locator(switch).click()
    expect(review.locator("html")).to_have_attribute("lang", "en")
    review.close()


def click_order_link(page, order_id):
    link = page.locator(f'a[href="/orders/{order_id}"]').first
    expect(link).to_be_visible()
    link.click()
    page.wait_for_url(f"**/orders/{order_id}")


def main():
    with sync_playwright() as playwright:
        executable = os.environ.get("CHROMIUM_PATH")
        launch = {"headless": True}
        if executable:
            launch["executable_path"] = executable
        browser = playwright.chromium.launch(**launch)
        customer_ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
        weaver_ctx = browser.new_context(viewport={"width": 390, "height": 844})
        customer = customer_ctx.new_page()
        weaver = weaver_ctx.new_page()
        customer.set_default_timeout(10000)
        weaver.set_default_timeout(10000)
        failures = []
        customer.on("pageerror", lambda error: failures.append(str(error)))
        weaver.on("pageerror", lambda error: failures.append(str(error)))

        register(customer, BASE, role="Buyer")
        register(weaver, BASE, role="Weaver")

        customer.goto(f"{BASE}/studio?product=bookmark")
        advance_to_lettering(customer)
        customer.locator("#inscription").fill("Amna")
        review_design(customer)
        expect(customer.locator("#request-personalization")).to_have_text("Amna")
        customer.locator("#request-route").select_option(args.route, force=True)
        if args.route == "uae":
            customer.locator("#request-address").fill("Al Dhafra, Abu Dhabi")
        total = "AED 60" if args.route == "uae" else "AED 35"
        expect(customer.locator("#request-total")).to_have_text(total)
        snap(customer, "request")
        customer.locator("#request-form button[type=submit]").click()
        customer.wait_for_url("**/orders/**")
        order_id = customer.url.rsplit("/", 1)[-1]
        expect(customer.get_by_text("Finding your weaver")).to_be_visible(timeout=1000) if customer.get_by_text("Finding your weaver").count() else None
        snap(customer, "assigned")

        # The registered weaver is the only eligible account in this isolated database.
        weaver.goto(f"{BASE}/maker")
        snap(weaver, "work")
        click_order_link(weaver, order_id)
        expect(weaver.locator("h1")).to_have_text("Bookmark")
        snap(weaver, "offer-mobile")

        weaver.get_by_role("button", name="Accept request").click()
        weaver.wait_for_url(f"**/orders/{order_id}")
        weaver.get_by_role("link", name="Message customer").click()
        weaver.wait_for_url(f"**/orders/{order_id}/messages*")
        expect(weaver.locator("#chat-terms")).to_contain_text("Your compensation")
        expect(weaver.locator("#chat-terms strong")).to_have_text("AED 25")
        weaver.locator("#message").fill("I can weave this bookmark in the selected colors.")
        weaver.get_by_role("button", name="Send message").click()
        expect(weaver.locator("#chat-timeline")).to_contain_text("I can weave this bookmark")
        snap(weaver, "message")

        customer.goto(f"{BASE}/orders/{order_id}")
        customer.get_by_role("link", name="Message your weaver").click()
        customer.wait_for_url(f"**/orders/{order_id}/messages*")
        expect(customer.locator("#chat-timeline").get_by_text("I can weave this bookmark in the selected colors.")).to_be_visible()
        expect(customer.locator("#chat-terms")).not_to_contain_text("Your compensation")
        expect(customer.locator("#chat-terms strong")).to_have_text(total)
        customer.locator("#message").fill("Thank you. Please go ahead.")
        customer.get_by_role("button", name="Send message").click()
        expect(customer.locator("#chat-timeline")).to_contain_text("Please go ahead.")
        snap(customer, "message-reply")

        customer.goto(f"{BASE}/orders/{order_id}")
        expect(customer.locator(".customer-checkout")).to_be_visible()
        checkout = customer.locator(".customer-checkout")
        route = checkout.locator("#checkout-route")
        expect(route).to_have_value(args.route)
        expect(checkout.locator("output")).to_have_text(total)
        # Preview a different fee. A changed total must not offer one-click payment.
        route.select_option("pickup" if args.route == "uae" else "uae", force=True)
        expect(checkout.locator("output")).to_have_text("AED 35" if args.route == "uae" else "AED 60")
        expect(checkout.get_by_role("button", name="Review revised total")).to_be_visible()
        expect(checkout.locator(".checkout-testing")).to_be_hidden()
        route.select_option(args.route, force=True)
        expect(checkout.locator("output")).to_have_text(total)
        expect(checkout.get_by_role("button", name="Confirm test payment")).to_be_visible()
        checkout.locator(".checkout-testing summary").click()
        checkout.get_by_role("button", name="Simulate a failed payment").click()
        expect(checkout.locator(".checkout-failed")).to_be_visible()
        snap(customer, "payment-retry")
        checkout.get_by_role("button", name="Confirm test payment").click()
        expect(customer.locator(".payment-confirmation")).to_contain_text("Order confirmed")
        snap(customer, "paid")

        weaver.goto(f"{BASE}/maker")
        click_order_link(weaver, order_id)
        weaver.get_by_role("button", name="Start weaving").click()
        weaver.wait_for_url(f"**/orders/{order_id}")
        expect(weaver.get_by_text("Weaving in progress")).to_be_visible()
        snap(weaver, "weaving-mobile")
        weaver.get_by_role("link", name="Open weaving worksheet").click()
        expect(weaver.locator(".worksheet-table")).to_be_visible()
        snap(weaver, "worksheet")
        weaver.go_back()

        weaver.get_by_role("link", name="Add finished piece photo").click()
        weaver.wait_for_url(f"**/orders/{order_id}/photo/edit")
        snap(weaver, "upload")
        image_path = OUT / "finished-piece-test.png"
        if args.matrix:
            # Campaign illustration used only as a synthetic upload on the isolated test server.
            with Image.open(Path(__file__).resolve().parents[1] / "static/collection/study-3.webp") as sample:
                sample.save(image_path)
        else:
            Image.new("RGB", (48, 48), "#a34d36").save(image_path)
        weaver.locator("#photo").set_input_files(str(image_path))
        weaver.get_by_role("button", name="Save photograph").click()
        weaver.wait_for_url(f"**/orders/{order_id}#textile-inspection")
        expect(weaver.locator("#textile-inspection")).to_be_visible()
        zoom = weaver.locator(".comparison-zoom input")
        expect(zoom).to_be_visible()
        zoom.press("End")
        assert weaver.locator(".loom-photo").evaluate("el => el.scrollWidth > el.clientWidth")
        zoom.press("Home")
        snap(weaver, "inspection")
        for name in ("check_dimensions", "check_colors", "check_personalization", "check_finish"):
            weaver.locator(f'input[name="{name}"]').check()
        weaver.get_by_role("button", name="Mark weaving complete").click()
        weaver.wait_for_url(f"**/orders/{order_id}")
        expect(weaver.get_by_text("Ready for handover")).to_be_visible()
        snap(weaver, "ready-mobile")

        weaver.get_by_role("button", name="Confirm handover").click()
        weaver.wait_for_url(f"**/orders/{order_id}")
        customer.goto(f"{BASE}/orders/{order_id}")
        if args.route == "pickup":
            expect(customer.get_by_role("button", name="Confirm pickup")).to_be_visible()
            customer.get_by_role("button", name="Confirm pickup").click()
        else:
            expect(customer.get_by_role("button", name="Confirm I received it")).to_be_visible()
            customer.get_by_role("button", name="Confirm I received it").click()
        customer.wait_for_url(f"**/orders/{order_id}")
        expect(customer.get_by_text("Your textile journey is complete.")).to_be_visible()
        snap(customer, "complete")
        passport = customer.get_by_role("link", name="View public record")
        expect(passport).to_be_visible()
        passport.click()
        customer.wait_for_url("**/verify/**")
        expect(customer.locator("h1")).to_be_visible()
        expect(customer.get_by_text("Valid record")).to_be_visible()
        snap(customer, "passport")

        weaver.goto(f"{BASE}/maker/earnings")
        credit = weaver.locator(".weaver-earning-row").filter(has_text=order_id[:8].upper())
        expect(credit).to_contain_text("Completed")
        expect(credit).to_contain_text("AED 25")
        snap(weaver, "earnings")
        customer.goto(f"{BASE}/orders")
        snap(customer, "orders")

        # Switch the customer account to Arabic and verify a real RTL order page.
        customer.goto(f"{BASE}/orders/{order_id}")
        customer.locator('form[action="/language"] button').click()
        customer.wait_for_load_state("networkidle")
        assert customer.locator("html").get_attribute("lang") == "ar"
        assert customer.locator("html").get_attribute("dir") == "rtl"
        snap(customer, "complete-ar")
        assert not failures, failures
        print(f"PASS route={args.route} order={order_id} screenshots={OUT}")
        browser.close()


if __name__ == "__main__":
    main()
