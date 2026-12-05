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
from uuid import uuid4

from PIL import Image
from playwright.sync_api import expect, sync_playwright


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--route", choices=("uae", "pickup"), default="uae")
parser.add_argument("--base-url", default=os.environ.get("SADU_BASE_URL", "http://127.0.0.1:3000"))
parser.add_argument("--output", default=os.environ.get("SADU_E2E_OUTPUT", "qa/lifecycle-output"))
args = parser.parse_args()
BASE = args.base_url.rstrip("/")
OUT = Path(args.output).resolve()
OUT.mkdir(parents=True, exist_ok=True)


def snap(page, name):
    page.screenshot(path=str(OUT / f"{args.route}-{name}.png"), full_page=True, animations="disabled")


def register(page, role):
    email = f"{role.lower()}-{uuid4().hex[:10]}@example.test"
    page.goto(f"{BASE}/register?next=%2Faccount")
    page.locator("#account-email").fill(email)
    page.locator("#account-password").fill("market-demo-password")
    page.locator(f'input[name="role"][value="{role}"]').check()
    page.locator(".auth-form button").click()
    page.wait_for_load_state("networkidle")
    return email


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

        register(customer, "buyer")
        register(weaver, "maker")

        customer.goto(f"{BASE}/studio?product=bookmark")
        customer.locator("#editor-tab-lettering").click()
        customer.locator("#inscription").fill("Amna")
        customer.locator("#show-request").click()
        expect(customer.locator("#request-dialog")).to_be_visible()
        snap(customer, "request")
        customer.locator("#request-form button[type=submit]").click()
        customer.wait_for_url("**/orders/**")
        order_id = customer.url.rsplit("/", 1)[-1]
        expect(customer.get_by_text("Finding your weaver")).to_be_visible(timeout=1000) if customer.get_by_text("Finding your weaver").count() else None
        snap(customer, "assigned")

        # The registered weaver is the only eligible account in this isolated database.
        weaver.goto(f"{BASE}/maker")
        click_order_link(weaver, order_id)
        expect(weaver.locator("h1")).to_have_text("Bookmark")
        snap(weaver, "offer-mobile")

        weaver.get_by_role("link", name="Message customer").click()
        weaver.wait_for_url(f"**/orders/{order_id}/messages")
        weaver.locator("#message").fill("I can weave this bookmark in the selected colors.")
        weaver.get_by_role("button", name="Send message").click()
        weaver.wait_for_load_state("networkidle")
        snap(weaver, "message")

        customer.goto(f"{BASE}/orders/{order_id}")
        customer.get_by_role("link", name="Message your weaver").click()
        customer.wait_for_url(f"**/orders/{order_id}/messages")
        expect(customer.get_by_text("I can weave this bookmark in the selected colors.")).to_be_visible()
        customer.locator("#message").fill("Thank you. Please go ahead.")
        customer.get_by_role("button", name="Send message").click()
        customer.wait_for_load_state("networkidle")
        snap(customer, "message-reply")

        weaver.goto(f"{BASE}/maker")
        click_order_link(weaver, order_id)
        weaver.get_by_role("button", name="Accept request").click()
        weaver.wait_for_url(f"**/orders/{order_id}")
        customer.goto(f"{BASE}/orders/{order_id}")
        expect(customer.locator(".customer-checkout")).to_be_visible()
        checkout = customer.locator(".customer-checkout")
        if args.route == "uae":
            checkout.locator("#checkout-route").select_option("uae")
            customer.locator("#checkout-address").fill("Al Dhafra, Abu Dhabi")
        else:
            checkout.locator("#checkout-route").select_option("pickup")
        # Exercise the retry path before confirming the successful demo payment.
        checkout.get_by_role("button", name="Simulate payment failure").click()
        customer.wait_for_url(f"**/orders/{order_id}")
        reprice_notice = customer.get_by_text("Your delivery choice changed the total.")
        if reprice_notice.count():
            # Selecting a different route issues a fresh quote; make the failed
            # attempt only after reviewing that newly displayed total.
            customer.locator(".customer-checkout").get_by_role("button", name="Simulate payment failure").click()
            customer.wait_for_url(f"**/orders/{order_id}")
        expect(customer.get_by_text("The last demo payment did not complete.")).to_be_visible()
        snap(customer, "payment-retry")
        checkout = customer.locator(".customer-checkout")
        if args.route == "uae":
            checkout.locator("#checkout-route").select_option("uae")
            customer.locator("#checkout-address").fill("Al Dhafra, Abu Dhabi")
        else:
            checkout.locator("#checkout-route").select_option("pickup")
        checkout.get_by_role("button", name="Confirm demo purchase").click()
        customer.wait_for_url(f"**/orders/{order_id}")
        expect(customer.get_by_text("Purchase confirmed.")).to_be_visible()
        snap(customer, "paid")

        weaver.goto(f"{BASE}/maker")
        click_order_link(weaver, order_id)
        weaver.get_by_role("button", name="Start weaving").click()
        weaver.wait_for_url(f"**/orders/{order_id}")
        expect(weaver.get_by_text("Weaving in progress")).to_be_visible()
        snap(weaver, "weaving-mobile")

        weaver.get_by_role("link", name="Add finished piece photo").click()
        weaver.wait_for_url(f"**/orders/{order_id}/photo/edit")
        image_path = OUT / "finished-piece-test.png"
        Image.new("RGB", (48, 48), "#a34d36").save(image_path)
        weaver.locator("#photo").set_input_files(str(image_path))
        weaver.get_by_role("button", name="Save photograph").click()
        weaver.wait_for_url(f"**/orders/{order_id}")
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
        expect(customer.get_by_text("Valid demo record")).to_be_visible()
        snap(customer, "passport")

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
