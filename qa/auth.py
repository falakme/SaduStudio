"""Create isolated accounts for browser checks."""

from urllib.parse import urlencode
from uuid import uuid4


PASSWORD = "sadu-test-password"


def register(page, base_url, destination="/account"):
    email = f"{uuid4().hex}@example.test"
    query = urlencode({"next": destination})
    page.goto(f"{base_url}/sign-in?{query}")
    page.locator("#account-email").fill(email)
    page.locator("#account-password").fill(PASSWORD)
    page.locator(".auth-form button").click()
    page.wait_for_url(f"{base_url}{destination}")
    return email
