"""Sign into accounts for browser checks."""

import os
from urllib.parse import urlencode
from uuid import uuid4


PASSWORD = "sadu-test-password"


def continue_with_email(page, base_url, email, password, destination, role=None):
    query = urlencode({"next": destination})
    page.goto(f"{base_url}/sign-in?{query}")
    page.locator("#account-email").fill(email)
    page.locator("#account-password").fill(password)
    if role:
        page.get_by_role("radio", name=role, exact=True).check()
    page.locator(".auth-form button").click()
    page.wait_for_url(f"{base_url}{destination}")


def register(page, base_url, destination="/account", role="Buyer"):
    email = f"{uuid4().hex}@example.test"
    continue_with_email(page, base_url, email, PASSWORD, destination, role)
    return email


def sign_in_as_admin(page, base_url, destination="/operator"):
    password = os.environ.get("SADU_OPERATIONS_PASSWORD")
    if not password:
        raise RuntimeError("Provision the demo admin and set SADU_OPERATIONS_PASSWORD for the browser checks.")
    continue_with_email(page, base_url, "admin@falak.me", password, destination)
