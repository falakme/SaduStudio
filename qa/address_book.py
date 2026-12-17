"""Exercise the address book on an isolated local app with the default delivery regions."""
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from address_flow import fill_uae, select_route
from auth import register
from studio_flow import advance_to_lettering, review_design

BASE = os.environ.get("SADU_BASE_URL", "http://127.0.0.1:3000").rstrip("/")
OUT = Path(os.environ.get("SADU_ADDRESS_OUTPUT", "qa/output/addresses"))
EMIRATES = {
    "AE-AZ": "Al Ain", "AE-DU": "Dubai", "AE-SH": "Khor Fakkan", "AE-AJ": "Ajman",
    "AE-UQ": "Umm Al Quwain", "AE-RK": "Ras Al Khaimah", "AE-FU": "Fujairah",
}
# ISO code, locality, postal, subdivision, national phone and expected E.164 value.
INTERNATIONAL = [
    ("GB", "London", "SW1A 2AA", None, "02079460123", "+442079460123"),
    ("US", "Oakland", "94607", "US-CA", "4155550148", "+14155550148"),
    ("CA", "Toronto", "M5V 3A8", "CA-ON", "4165550152", "+14165550152"),
    ("SA", "الرياض", "", None, "0501234567", "+966501234567"),
]


def snapshot(page, name):
    for width in (1440, 768, 390):
        page.set_viewport_size({"width": width, "height": 844})
        page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
        page.evaluate("document.fonts.ready")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (name, width)
        page.screenshot(path=OUT / f"{name}-{width}.png", full_page=True, animations="disabled")


def change_book(page, button="save"):
    with page.expect_response(lambda res: res.url == BASE + "/api/addresses"
                              and res.request.method == "POST") as response:
        page.locator("#address-" + button).click()
    assert response.value.ok, (button, response.value.status)
    data = response.value.json()
    if button != "delete":
        expect(page.locator("#address-saved")).to_have_value(data["selected"])
    return data


def new_entry(page, route):
    page.locator("#address-saved").select_option("")
    select_route(page, route)


def international(page):
    def field(key):
        return page.locator("#address-international-" + key)

    new_entry(page, "international")
    field("name").fill("Élodie Al Aïn")
    field("country").focus()
    expect(page.locator("#address-international-country-choices [role=option]")).to_have_count(249)
    field("country").fill("fran")
    page.locator("#address-international-country-choices [data-iso=FR]").tap()
    expect(page.locator(".destination-countries")).to_contain_text("can’t deliver")
    page.locator("#request-form button[type=submit]").click()
    expect(field("country")).to_have_attribute("aria-invalid", "true")
    expect(field("name")).to_have_value("Élodie Al Aïn")
    field("country").fill("United Kingdom")
    field("country").press("Enter")
    expect(field("country")).to_have_value("GB")
    field("phone_country").fill("+1")
    for code in ("US","CA"):
        expect(page.locator(f"#address-international-phone_country-choices [data-iso={code}]")).to_be_visible()
    page.locator("#address-international-phone_country-choices [data-iso=CA]").click()
    expect(field("phone_country")).to_have_value("CA")
    expect(field("country")).to_have_value("GB")
    expect(field("name")).to_have_value("Élodie Al Aïn")
    for country, city, postal, state, phone, expected in INTERNATIONAL:
        new_entry(page, "international")
        field("country").fill(country)
        field("country").press("Tab")
        field("name").fill("فاطمة Liwa")
        field("line1").fill("12 QA Street")
        field("city").fill(city)
        if state:
            field("state").select_option(state)
        else:
            expect(field("state")).to_be_hidden()
        if postal:
            field("postal").fill(postal)
        field("phone_country").fill(country)
        field("phone").fill(phone)
        field("phone").blur()
        data = change_book(page)
        saved = next(item["address"] for item in data["entries"] if item["id"] == data["selected"])
        assert saved["phone"] == expected and saved["country"] == country
        assert saved["postal"] == postal and saved["state"] == (state or "")
        if country == "CA":
            snapshot(page, "international-ca")


def run(browser):
    page = browser.new_page(reduced_motion="reduce", has_touch=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(10000)
    register(page, BASE, "/studio?product=scarf")
    advance_to_lettering(page)
    page.locator("#lettering-none").check()
    review_design(page)
    select_route(page, "uae")
    page.locator("#request-form button[type=submit]").click()
    expect(page.locator("#address-uae-name")).to_have_attribute("aria-invalid", "true")
    fill_uae(page)
    phone = page.locator("#address-uae-phone")
    phone.fill("123")
    page.locator("#request-form button[type=submit]").click()
    expect(phone).to_have_attribute("aria-invalid", "true")
    snapshot(page, "invalid-phone")
    for i, (emirate, city) in enumerate(EMIRATES.items()):
        if i:
            new_entry(page, "uae")
        fill_uae(page, emirate, city)
        result = change_book(page)
        assert len(result["entries"]) == i + 1
        entry = next(row for row in result["entries"] if row["id"] == result["selected"])
        assert entry["address"]["emirate"] == emirate and entry["address"]["city"] == city
        assert entry["address"]["phone"] == "+971501234567"
    key = result["selected"]
    page.locator("#address-uae-building").fill("Villa 12")
    updated = change_book(page)
    assert len(updated["entries"]) == 7
    assert next(row for row in updated["entries"] if row["id"] == key)["address"]["building"] == "Villa 12"
    book = change_book(page, "default")
    assert [item["id"] for item in book["entries"] if item["preferred"]] == [key]
    page.reload()
    expect(page.locator("#address-saved")).to_have_value(key)
    expect(page.locator("#address-uae-building")).to_have_value("Villa 12")
    international(page)
    page.once("dialog", lambda dialog: dialog.accept())
    result = change_book(page, "delete")
    assert len(result["entries"]) == 10
    page.locator("#address-saved").select_option(key)
    page.locator(".lang-btn").click()
    expect(page.locator("html")).to_have_attribute("dir", "rtl")
    expect(page.locator("#address-uae-building")).to_have_value("Villa 12")
    snapshot(page, "uae-ar")
    phone_region = page.locator("#address-uae-phone_country")
    phone_region.fill("٩٧١")
    phone_region.press("ArrowDown")
    phone_region.press("Enter")
    expect(phone_region).to_have_value("AE")
    select_route(page, "international")
    destination = page.locator("#address-international-country")
    destination.fill("كندا")
    destination.press("Enter")
    expect(destination).to_have_value("CA")
    expect(page.locator("#address-international-state")).to_be_visible()
    other = browser.new_page()
    register(other, BASE)
    assert other.request.get(BASE + "/api/addresses").json()["entries"] == []
    token = other.locator('input[name="csrf"]').first.input_value()
    response = other.request.post(BASE + "/api/addresses", headers={"X-CSRF-Token": token},
                                  data={"action": "delete", "id": key})
    assert response.status == 404
    assert not errors, errors
    print("PASS address validation, seven emirates, GB/US/CA/SA, save/edit/default/delete, account isolation")


if __name__ == "__main__":
    if urlsplit(BASE).hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Use a disposable local app")
    OUT.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        run(browser)
        browser.close()
