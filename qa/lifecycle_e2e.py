"""Browser acceptance path for a customer order with manual payment reconciliation by Operations.

Run against a fresh local Flask app with a disposable SADU_DATA_DIR and a
provisioned SADU_OPERATIONS_PASSWORD in both environments. Example:

  SADU_BASE_URL=http://127.0.0.1:3118 CHROMIUM_PATH=/usr/bin/chromium \
    python qa/lifecycle_e2e.py --route uae --output qa/lifecycle-output

Run again with ``--route pickup`` to exercise local collection.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
from auth import register, sign_in_as_admin
from address_flow import fill_uae, select_route
from urllib.parse import urlsplit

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
if urlsplit(BASE).hostname not in {"localhost", "127.0.0.1", "::1"}:
    raise ValueError("Use an isolated local app for test payments and tracking data")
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
        select_route(customer, args.route)
        if args.route == "uae":
            fill_uae(customer)
            with customer.expect_response(lambda r: r.url == BASE + "/api/addresses" and r.request.method == "POST") as saved:
                customer.locator("#address-save").click()
            assert saved.value.ok
            address = saved.value.json()["entries"][0]
        total = "AED 60" if args.route == "uae" else "AED 35"
        expect(customer.locator("#request-total")).to_have_text(total)
        snap(customer, "request")
        customer.locator("#request-form button[type=submit]").click()
        customer.wait_for_url("**/orders/**")
        order_id = customer.url.rsplit("/", 1)[-1]
        expect(customer.get_by_text("Finding your weaver")).to_be_visible(timeout=1000) if customer.get_by_text("Finding your weaver").count() else None
        snap(customer, "assigned")
        if args.route == "uae":
            # Changing an address after submission must not alter the order snapshot.
            address["address"]["building"] = "Changed after submission"
            token = customer.locator('input[name="csrf"]').first.input_value()
            result = customer.request.post(BASE + "/api/addresses", headers={"X-CSRF-Token": token},
                                           data={**address, "action": "update"})
            assert result.ok and result.json()["entries"][0]["address"]["building"] == "Changed after submission"

        # The registered weaver is the only eligible account in this isolated database.
        weaver.goto(f"{BASE}/maker")
        snap(weaver, "work")
        click_order_link(weaver, order_id)
        expect(weaver.locator("h1")).to_have_text("Bookmark")
        snap(weaver, "offer-mobile")

        weaver.get_by_role("button", name="Accept request").click()
        weaver.wait_for_url(f"**/orders/{order_id}")
        # Even an assigned weaver cannot start production before checkout.
        token = weaver.locator('input[name="csrf"]').first.input_value()
        premature = weaver.request.post(f"{BASE}/orders/{order_id}/start", form={"csrf": token})
        assert premature.status == 409, premature.status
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
        expect(checkout.locator("[name=route], [name=address], #checkout-route")).to_have_count(0)
        expect(customer.locator("#checkout-grand-total")).to_have_text(total)
        if args.route == "uae":
            expect(customer.locator(".delivery-recap")).to_contain_text("QA Building")
        # A stale price must never cause a successful payment.
        approved = checkout.locator("[name=approved_total]")
        amount = approved.input_value()
        pay = checkout.get_by_role("button", name="Accept quote", exact=True)
        expect(checkout.locator("input:not([type=hidden])")).to_have_count(0)
        expect(checkout.locator("button")).to_have_count(1)
        compensation = "AED 25"
        if args.route == "pickup":
            # The buyer keeps the original checkout open while the weaver revises it.
            weaver.goto(f"{BASE}/orders/{order_id}")
            weaver.locator("#maker-quote-edit summary").click()
            revision = weaver.locator("#revise-price")
            revision.locator("[name=item]").fill("40")
            revision.locator("[name=note]").fill("Extra finishing time for the lettering")
            compensation = "AED 30"
            expect(revision.locator("output")).to_contain_text(compensation)
            snap(weaver, "revised-price")
            revision.locator("button").click()
            expect(weaver.locator(".weaver-order-terms")).to_contain_text(compensation)
            stale = checkout.evaluate("form => Object.fromEntries(new FormData(form))")
            response = customer.request.post(f"{BASE}/orders/{order_id}/checkout",
                                             headers={"X-CSRF-Token": stale["csrf"]}, data=stale)
            assert response.ok and response.json()["state"] == "approval_required"
            assert response.json()["total"] == 4000
            customer.reload()
            expect(customer.locator("#checkout-grand-total")).to_have_text("AED 40")
            expect(approved).to_have_value("4000")
            amount = "4000"
            snap(customer, "revised-checkout")
        approved.evaluate("el => el.value = '1'")
        pay.click()
        expect(customer.locator(".payment-confirmation")).to_have_count(0)
        expect(approved).to_have_value(amount)
        pay.click()
        expect(customer.locator(".payment-confirmation")).to_contain_text("Quote accepted")
        expect(customer.locator(".commission-heading .pill")).to_have_text("Payment pending")
        snap(customer, "payment-pending")
        premature = weaver.request.post(f"{BASE}/orders/{order_id}/start", form={"csrf": token})
        assert premature.status == 409
        operator = browser.new_page()
        operator.on("pageerror", lambda error: failures.append(str(error)))
        sign_in_as_admin(operator, BASE)
        operator.locator("#queue-stage").select_option("payment")
        click_order_link(operator, order_id)
        expect(operator.locator("input[name=amount]")).to_have_value(amount)
        operator.locator("input[name=verified]").check()
        snap(operator, "receipt-review")
        operator.get_by_role("button", name="Record external payment").click()
        expect(operator.locator(".commission-heading .pill")).to_have_text("Order confirmed")
        operator.close()
        customer.reload()
        expect(customer.locator(".payment-confirmation")).to_contain_text("Order confirmed")
        expect(customer.locator(".commission-quote")).to_contain_text("External payment recorded")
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

        if args.route != "pickup":
            expect(weaver.locator(".shipment-entry address")).to_contain_text("QA Building")
            carrier = weaver.locator("input[name=carrier]")
            tracking = weaver.locator("input[name=tracking]")
            expect(tracking).to_have_value("")
            carrier.fill("QA courier")
            tracking.fill("QA123456789")
        weaver.get_by_role("button", name="Confirm handover").click()
        weaver.wait_for_url(f"**/orders/{order_id}")
        customer.goto(f"{BASE}/orders/{order_id}")
        if args.route == "pickup":
            expect(customer.get_by_role("button", name="Confirm pickup")).to_be_visible()
            customer.get_by_role("button", name="Confirm pickup").click()
        else:
            expect(customer.locator("body")).to_contain_text("QA123456789")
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
        expect(credit).to_contain_text(compensation)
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
