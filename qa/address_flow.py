"""Inputs for disposable local browser fixtures."""


def select_route(page, route):
    page.locator(f'[name="fulfilment"][value="{route}"]').check()


def fill_uae(page, emirate="AE-AZ", city="Abu Dhabi"):
    page.locator("#address-uae-emirate").select_option(emirate)
    for field, value in {
        "name": "ليوا Hana", "phone": "0501234567", "city": city, "area": "Al Markaziyah",
        "street": "QA Street", "building": "QA Building",
    }.items():
        page.locator(f"#address-uae-{field}").fill(value)
