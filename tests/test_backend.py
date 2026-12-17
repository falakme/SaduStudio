"""Defensive backend checks for isolation, CSRF, revisions and allocation locking."""
import os
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch


_data = tempfile.TemporaryDirectory(prefix="sadu-backend-test-")
os.environ["SADU_DATA_DIR"] = _data.name

import app as web  # noqa: E402
import inspection  # noqa: E402
import store as s  # noqa: E402
from design import draft_recipe, encode, starter  # noqa: E402


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"OPENAI_API_KEY": ""}))
        web.app.config.update(TESTING=True)
        # Earlier waiting orders would otherwise consume the next test's capacity.
        path = os.path.join(_data.name, s.uid() + ".sqlite")
        source, target = sqlite3.connect(web.db_path), sqlite3.connect(path)
        try:
            source.backup(target)
        finally:
            source.close()
            target.close()
        self.enterContext(patch.object(web, "db_path", path))
        self.client = web.app.test_client()

    def rules(self):
        with web.app.app_context():
            return s.current_rules(web.db())

    def reviewed(self, client, payload, headers):
        proof = None
        for stage in range(1, 4):
            result = client.post("/api/studio/advance", headers=headers, json={
                "recipe": payload["recipe"], "stage": stage, "proof": proof,
                "no_lettering": not payload["recipe"].get("inscription")})
            self.assertEqual(result.status_code, 200, result.json)
            proof = result.json["proof"]
        return {**payload, "proof": proof}

    def submit(self, client, json, headers):
        return client.post("/api/quote-requests", json=self.reviewed(client, json, headers), headers=headers)

    def test_review_is_sequential_personal_and_bound_to_choices(self):
        headers = {"X-CSRF-Token": self.register()}
        recipe = starter(self.rules())
        def send(path, **changes):
            return self.client.post("/api/" + path, json={"recipe": recipe, **changes}, headers=headers)

        self.assertEqual(send("quote-requests").status_code, 422)
        self.assertEqual(send("studio/advance", stage=2).status_code, 422)
        first = send("studio/advance", stage=1).json["proof"]
        self.assertEqual(send("studio/advance", stage=3, proof=first, no_lettering=True).status_code, 422)
        second = send("studio/advance", stage=2, proof=first).json["proof"]
        self.assertEqual(send("studio/advance", stage=3, proof=second).status_code, 422)
        proof = send("studio/advance", stage=3, proof=second, no_lettering=True).json["proof"]
        other = web.app.test_client()
        self.assertEqual(other.post("/api/quote-requests", json={"recipe": recipe, "proof": proof},
                                    headers={"X-CSRF-Token": self.register(other)}).status_code, 422)
        recipe["locale"] = "ar"
        self.assertEqual(send("studio/progress").json["completed"], 3)
        recipe["inscription"] = "A"
        self.assertEqual(send("studio/progress").json["completed"], 2)
        self.assertEqual(send("quote-requests", proof=proof).status_code, 422)
        recipe["inscription"] = ""
        recipe["bands"][0]["repeat"] = 5 - recipe["bands"][0]["repeat"]
        self.assertEqual(send("studio/progress").json["completed"], 1)
        recipe["bands"][0]["repeat"] = 5 - recipe["bands"][0]["repeat"]
        recipe["palette"].reverse()
        self.assertEqual(send("studio/progress").json["completed"], 0)
        recipe["palette"].reverse()
        self.assertEqual(send("quote-requests", proof=proof).status_code, 200)
        self.assertEqual(send("quote-requests", proof=proof).status_code, 422)

    def test_studio_renders_only_the_selected_product_and_draft(self):
        headers = {"X-CSRF-Token": self.register()}
        rules = self.rules()
        for key, name in (("scarf", "Salma"), ("pillow", "Fatima")):
            draft = {**starter(rules, key), "inscription": name}
            self.assertEqual(self.client.post("/api/drafts", json={"recipe": draft},
                                              headers=headers).status_code, 204)
        for key, spec in web.PRODUCTS.items():
            page = self.client.get("/studio?product=" + key).get_data(as_text=True)
            self.assertIn("<title>Design a " + spec["name"].lower(), page)
            self.assertIn(f'{spec["width"]} × {spec["length"]} mm', page)
            self.assertNotIn("product-picker", page)
            self.assertEqual("Salma" in page, key == "scarf")
            self.assertEqual("Fatima" in page, key == "pillow")
        self.assertIn("<title>Design a pillow", self.client.get("/studio").get_data(as_text=True))

    def test_guest_review_preserves_existing_account_draft(self):
        email = f"{s.uid()}@example.test"
        account_headers = {"X-CSRF-Token": self.register(email=email)}
        original = starter(self.rules())
        self.client.post("/api/drafts", json={"recipe": original}, headers=account_headers)
        self.reviewed(self.client, {"recipe": original}, account_headers)
        guest = web.app.test_client()
        headers = {"X-CSRF-Token": self.csrf(guest)}
        new = {**original, "inscription": "Sara"}
        guest.post("/api/drafts", json={"recipe": new}, headers=headers)
        self.reviewed(guest, {"recipe": new}, headers)
        response = guest.post("/sign-in", data={
            "email": email, "password": "woven-demo-pass", "csrf": headers["X-CSRF-Token"],
            "next": f"/studio?product={new['product']}&review=1"})
        self.assertIn("design=", response.location)
        self.assertEqual(guest.get(response.location).status_code, 200)
        progress = guest.post("/api/studio/progress", json={"recipe": new},
                              headers={"X-CSRF-Token": self.csrf(guest)})
        self.assertEqual(progress.json["completed"], 3)
        with guest.session_transaction() as session:
            owner = session["buyer"]
        with web.app.app_context():
            row = web.db().execute("SELECT recipe FROM design_drafts WHERE workspace=?", (owner,)).fetchone()
            self.assertEqual(row["recipe"], encode(draft_recipe(original)))
            self.assertEqual(s.revision(web.db(), response.location.split("design=")[1].split("&")[0])["recipe"],
                             encode(draft_recipe(new)))

    def csrf(self, client=None):
        client = client or self.client
        client.get("/sign-in")
        with client.session_transaction() as session:
            return session["csrf"]

    def register(self, client=None, email=None, role="buyer"):
        client = client or self.client
        email = email or f"{s.uid()}@example.test"
        response = client.post("/register", data={
            "csrf": self.csrf(client), "email": email, "password": "woven-demo-pass", "role": role, "name": "Hana",
        })
        self.assertEqual(response.status_code, 302)
        return self.csrf(client)

    def sign_in_as_admin(self, client):
        with patch.dict(os.environ, {"SADU_OPERATIONS_PASSWORD": "test-operations-password"}):
            provisioned = web.app.test_cli_runner().invoke(args=["set-operations-password"])
        self.assertEqual(provisioned.exit_code, 0, provisioned.output)
        response = client.post("/sign-in", data={
            "csrf": self.csrf(client), "email": s.OPERATIONS_EMAIL.upper(), "password": "test-operations-password",
        })
        self.assertEqual(response.location, "/operator")
        return self.csrf(client)

    def record_external_payment(self, order_id, quote, total):
        operator = web.app.test_client()
        url = f"/orders/{order_id}/record_receipt"
        form = {"csrf": self.sign_in_as_admin(operator), "quote": quote, "amount": str(total)}
        self.assertEqual(operator.post(url, data=form).status_code, 409)
        form["verified"] = "yes"
        self.assertEqual(operator.post(url, data={**form, "amount": "1"}).status_code, 409)
        self.assertEqual(operator.post(url, data={**form, "quote": "stale"}).status_code, 409)
        self.assertEqual(operator.post(url, data=form).status_code, 302)
        self.assertEqual(operator.post(url, data=form).status_code, 409)
        with web.app.app_context():
            receipt = web.db().execute("SELECT * FROM payment_receipts WHERE order_id=?", (order_id,)).fetchone()
            self.assertEqual(receipt["quote_id"], quote)
            self.assertEqual(receipt["amount"], total)
            self.assertEqual(s.order_row(web.db(), order_id)["payment_state"], "recorded")

    def test_weaver_role_survives_sign_in_and_operations_is_reserved(self):
        email = f"{s.uid()}@example.test"
        token = self.register(email=email, role="maker")
        self.assertIn(b"Welcome, Hana", self.client.get("/maker").data)
        self.assertEqual(self.client.get("/maker/earnings").status_code, 200)
        self.assertNotIn(b"Operations", self.client.get("/maker").data)
        self.assertEqual(self.client.post("/view/operator", data={"csrf": token}).status_code, 403)
        self.assertEqual(self.client.get("/operator").status_code, 403)
        self.assertEqual(self.client.post("/api/quote-requests", headers={"X-CSRF-Token": token}).status_code, 403)
        other = web.app.test_client()
        response = other.post("/sign-in", data={
            "csrf": self.csrf(other), "email": email, "password": "woven-demo-pass", "role": "buyer",
        })
        self.assertEqual(response.location, "/maker")
        self.assertEqual(other.get("/maker").status_code, 200)
        guest = web.app.test_client()
        for email, role in ((s.OPERATIONS_EMAIL.upper(), "buyer"), (f"{s.uid()}@example.test", "operator")):
            response = guest.post("/sign-in", data={
                "csrf": self.csrf(guest), "email": email, "password": "woven-demo-pass", "role": role,
            })
            self.assertEqual(response.status_code, 400)
            self.assertEqual(guest.get("/account").status_code, 302)

    def test_weaver_cashout_saves_details_and_records_one_request(self):
        token = self.register(role="maker")
        with self.client.session_transaction() as session:
            maker_id = session["account"]
        with web.app.app_context():
            with s.write(web.db()):
                design_id, order_id = s.uid(), s.uid()
                web.db().execute("INSERT INTO designs VALUES (?, ?, ?)", (design_id, maker_id, s.uid()))
                web.db().execute("INSERT INTO revisions VALUES (?, 1, ?)", (design_id, encode(starter(s.current_rules(web.db())))))
                web.db().execute("""INSERT INTO orders (id, buyer, design, revision, route, state, created)
                    VALUES (?, ?, ?, 1, 'pickup', 'delivered', ?)""", (order_id, maker_id, design_id, s.now()))
                web.db().execute("INSERT INTO earnings_credit VALUES (?, ?, ?, ?)", (order_id, maker_id, 3500, s.now()))
        self.assertEqual(self.client.post('/maker/bank-details', data={
            'csrf': token, 'account_holder': 'Hana', 'bank_name': 'Example Bank', 'iban': 'AE070331234567890123456',
        }).status_code, 302)
        page = self.client.get('/maker/earnings')
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'Example Bank', page.data)
        self.assertNotIn(b'AE070331234567890123456', page.data)
        for _ in range(2):
            self.assertEqual(self.client.post('/maker/cashout', data={'csrf': token}).status_code, 302)
        self.assertEqual(self.client.post('/maker/bank-details', data={
            'csrf': token, 'account_holder': 'Hana', 'bank_name': 'Other Bank', 'iban': 'AE070331234567890123456',
        }).status_code, 409)
        with web.app.app_context():
            requests = web.db().execute('SELECT amount, status FROM cashout_requests WHERE maker = ?', (maker_id,)).fetchall()
        self.assertEqual([(row['amount'], row['status']) for row in requests], [(3500, 'pending')])

    def test_account_settings_and_delete_invalidate_existing_sessions(self):
        email = f"{s.uid()}@example.test"
        token = self.register(email=email, role="maker")
        other = web.app.test_client()
        other.post("/sign-in", data={"csrf": self.csrf(other), "email": email, "password": "woven-demo-pass"})
        self.assertEqual(self.client.post("/account/profile", data={"csrf": token, "name": "Salma"}).status_code, 302)
        self.assertIn(b"Welcome, Salma", self.client.get("/maker").data)
        self.assertEqual(self.client.post("/account/security", data={"csrf": token, "current_password": "wrong",
            "new_password": "new-password", "confirm_password": "new-password"}).status_code, 422)
        self.assertEqual(self.client.post("/account/security", data={"csrf": token, "current_password": "woven-demo-pass",
            "new_password": "new-password", "confirm_password": "new-password"}).status_code, 302)
        with self.client.session_transaction() as session:
            token = session["csrf"]
        self.assertEqual(other.get("/account").status_code, 302)
        self.assertEqual(self.client.post("/account/delete", data={"csrf": token, "password": "new-password", "confirm": "DELETE"}).status_code, 302)
        self.assertEqual(other.get("/account").status_code, 302)

    def test_login_limits_and_static_cache(self):
        token = self.csrf()
        email = f"{s.uid()}@example.test"
        with web.app.app_context():
            for _ in range(20):
                web.limit_attempts("auth-email", email, 20)
        response = self.client.post("/sign-in", data={"csrf": token, "email": email, "password": "wrong"})
        self.assertEqual(response.status_code, 429)
        with self.client.get("/static/studio.js?v=123") as asset:
            self.assertTrue(asset.cache_control.immutable)
        self.assertEqual(self.client.get("/studio").cache_control.no_store, True)

    def test_design_library_delete_is_owner_only_and_preserves_orders(self):
        token = self.register()
        headers = {"X-CSRF-Token": token}
        other = web.app.test_client()
        other_token = self.register(other)
        with self.client.session_transaction() as session:
            owner = session["buyer"]

        def selection(kind, target="all"):
            with web.app.app_context():
                rows = [row for row in web.library_rows(owner)[kind] if target in ("all", row["id"])]
                return {"csrf": token, "kind": kind, "target": target, "confirm": "delete",
                        "stamp": web.library_stamp(rows)}

        endpoint = "/orders/designs/delete"
        recipe = starter(self.rules(), "scarf")
        saved = self.client.post("/api/designs", json={"recipe": recipe}, headers=headers).json
        payload = {"recipe": recipe, "design": saved["design"], "version": 1}
        order = self.submit(self.client, payload, headers).json["url"]
        duplicate = "/studio?copy_order=" + order.split("/")[-1]
        form = selection("saved", saved["design"])
        self.assertEqual(other.post(endpoint, data={**form, "csrf": other_token}).status_code, 404)
        self.assertEqual(self.client.post(endpoint, data={**form, "csrf": ""}).status_code, 403)
        self.assertEqual(self.client.post(endpoint, data={**form, "confirm": ""}).status_code, 400)
        self.assertEqual(other.get(duplicate).status_code, 404)
        edited = {**payload, "recipe": {**recipe, "inscription": "Rima"}}
        self.assertEqual(self.client.post("/api/drafts", json=edited, headers=headers).status_code, 204)
        self.assertEqual(self.client.post(endpoint, data=form).status_code, 409)
        self.assertEqual(self.client.post(endpoint, data=selection("drafts", "design:" + saved["design"])).status_code, 303)
        self.assertEqual(self.client.get(saved["resume"]).status_code, 200)
        self.assertEqual(self.client.post(endpoint, data=selection("saved", saved["design"])).status_code, 303)
        self.assertEqual(self.client.get(saved["resume"]).status_code, 404)
        self.assertEqual(self.client.get("/studio?design=" + saved["design"]).status_code, 404)
        self.assertEqual(self.client.post("/api/designs", json=edited, headers=headers).status_code, 404)
        self.assertEqual(self.client.get(order).status_code, 200)
        self.assertEqual(self.client.get(duplicate).status_code, 200)
        for product in ("scarf", "pillow"):
            payload = {"recipe": starter(self.rules(), product)}
            self.client.post("/api/designs", json=payload, headers=headers)
            self.client.post("/api/drafts", json=payload, headers=headers)
        stale = selection("drafts")
        self.client.post("/api/drafts", json={"recipe": starter(self.rules(), "dress")}, headers=headers)
        self.assertEqual(self.client.post(endpoint, data=stale).status_code, 409)
        self.assertEqual(self.client.post(endpoint, data=selection("saved")).status_code, 303)
        with web.app.app_context():
            self.assertEqual(len(web.library_rows(owner)["drafts"]), 3)
            self.assertEqual(len(web.library_rows(owner)["saved"]), 0)
        self.assertEqual(self.client.post(endpoint, data=selection("drafts")).status_code, 303)
        with web.app.app_context():
            self.assertFalse(web.library_rows(owner)["drafts"])
            self.assertEqual(s.revision(web.db(), saved["design"], 1)["recipe"], encode(web.validate(recipe, self.rules())))

    def test_sign_in_restores_account_drafts_designs_and_orders(self):
        email = f"{s.uid()}@example.test"
        guest_token = self.csrf()
        draft = {**starter(self.rules(), "pillow"), "bands": [], "inscription": "Still editing!"}
        response = self.client.post("/api/drafts", json={"recipe": draft}, headers={"X-CSRF-Token": guest_token})
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.client.get("/orders").status_code, 302)
        self.assertEqual(self.client.post("/api/designs", json={"recipe": draft},
                                          headers={"X-CSRF-Token": guest_token}).status_code, 401)
        token = self.register(email=email)
        self.assertNotEqual(token, guest_token)
        response = self.submit(self.client, json={"recipe": starter(self.rules()), "route": "pickup"},
                                    headers={"X-CSRF-Token": token})
        self.assertEqual(response.status_code, 200)
        order_url = response.json["url"]

        with web.app.app_context():
            saved = web.db().execute("SELECT password_hash FROM accounts WHERE email = ?", (email,)).fetchone()
            self.assertNotEqual(saved["password_hash"], "woven-demo-pass")

        other = web.app.test_client()
        registration = other.get("/register?next=/orders")
        self.assertEqual(registration.status_code, 200)
        self.assertIn(b"Create an account", registration.data)
        self.assertNotIn(b"Sign in</h1>", registration.data)
        sign_in_page = other.get("/sign-in?next=/orders")
        self.assertEqual(sign_in_page.status_code, 200)
        self.assertIn(b"Sign in</h1>", sign_in_page.data)
        self.assertNotIn(b"New account type", sign_in_page.data)
        denied = other.post("/sign-in", data={
            "csrf": self.csrf(other), "email": email, "password": "the-wrong-password",
        })
        self.assertEqual(denied.status_code, 400)
        self.assertIn(b"That email and password do not match.", denied.data)
        self.assertEqual(other.get("/account").status_code, 302)
        signed_in = other.post("/sign-in", data={
            "csrf": self.csrf(other), "email": email.upper(), "password": "woven-demo-pass", "next": "//example.test",
        })
        self.assertEqual(signed_in.location, "/account")
        self.assertIn(b"Still editing!", other.get("/studio?product=pillow").data)
        self.assertIn(b"Saved designs", other.get("/orders").data)
        self.assertEqual(other.get(order_url).status_code, 200)
        other.post("/sign-out", data={"csrf": self.csrf(other)})
        self.assertEqual(other.get(order_url).status_code, 302)
        self.assertNotIn(b"Still editing!", other.get("/studio?product=pillow").data)

    def test_registration_keeps_existing_commissions_in_the_browser_workspace(self):
        self.csrf()
        with self.client.session_transaction() as session:
            workspace = session["buyer"]
        design_id, order_id = s.uid(), s.uid()
        with web.app.app_context():
            with s.write(web.db()):
                web.db().execute("INSERT INTO designs VALUES (?, ?, ?)", (design_id, workspace, s.uid()))
                web.db().execute("INSERT INTO revisions VALUES (?, 1, ?)", (design_id, encode(starter(s.current_rules(web.db())))))
                web.db().execute("""INSERT INTO orders (id, buyer, design, revision, route, state, created)
                    VALUES (?, ?, ?, 1, 'pickup', 'review', ?)""", (order_id, workspace, design_id, s.now()))
        self.register()
        self.assertEqual(self.client.get(f"/orders/{order_id}").status_code, 200)

    def test_draft_autosave_cannot_replace_a_new_design_revision(self):
        token = self.register()
        headers = {"X-CSRF-Token": token}
        first = self.client.post("/api/designs", json={"recipe": starter(self.rules())}, headers=headers).json
        edit = {**starter(self.rules()), "inscription": "Amna"}
        payload = {"recipe": edit, "design": first["design"], "version": 1}
        self.assertEqual(self.client.post("/api/drafts", json=payload, headers=headers).status_code, 204)
        self.assertEqual(self.client.post("/api/designs", json=payload, headers=headers).json["version"], 2)
        self.assertEqual(self.client.post("/api/drafts", json=payload, headers=headers).status_code, 409)
        with web.app.app_context():
            count = web.db().execute("SELECT COUNT(*) FROM design_drafts WHERE scope = ?",
                                     (f"design:{first['design']}",)).fetchone()[0]
        self.assertEqual(count, 0)

    def test_mutations_require_csrf(self):
        response = self.client.post("/api/designs", json={"recipe": {}})
        self.assertEqual(response.status_code, 403)

    def test_public_discovery(self):
        import json
        import re
        import xml.etree.ElementTree as ET
        sitemap = ET.fromstring(self.client.get("/sitemap.xml").data)
        urls = [el.text for el in sitemap.findall(".//{*}loc")]
        self.assertEqual(set(urls), {web.SITE + path for path in ("/", "/shop", "/ar", "/ar/shop")})
        self.assertIn("Sitemap: " + web.SITE + "/sitemap.xml", self.client.get("/robots.txt").text)
        titles, descriptions = set(), set()
        for url in urls:
            response = web.app.test_client().get(url.removeprefix(web.SITE))
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("X-Robots-Tag", response.headers)
            html = response.text
            self.assertIn(f'rel="canonical" href="{url}"', html)
            self.assertIn(f'property="og:url" content="{url}"', html)
            for locale in ("ar", "en", "x-default"):
                self.assertIn(f'hreflang="{locale}"', html)
            titles.add(re.search(r"<title>(.*?)</title>", html)[1])
            descriptions.add(re.search(r'name="description" content="([^"]+)"', html)[1])
            self.assertNotIn('href="#shop"', html)
            data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html)[1])
            self.assertEqual(data["@context"], "https://schema.org")
            if url.endswith("/shop"):
                self.assertNotIn("<footer", html)
                self.assertEqual(len(data["itemListElement"]), 4)
                for key in web.PRODUCTS:
                    self.assertIn(f'href="/studio?product={key}"', html)
            else:
                self.assertIn("<footer", html)
        self.assertEqual((len(titles), len(descriptions)), (4, 4))
        self.assertEqual(self.client.get("/shop?ref=campaign").location, "/shop")

    def test_only_clean_storefront_is_indexable(self):
        home = self.client.get("/")
        self.assertNotIn("X-Robots-Tag", home.headers)
        self.assertIn(b'property="og:image"', home.data)
        for path in ("/studio", "/sign-in", "/orders", "/?intro=1", "/missing"):
            response = self.client.get(path)
            self.assertEqual(response.headers["X-Robots-Tag"], "noindex, nofollow")
            self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_health_reports_release(self):
        with patch.dict(os.environ, {"SADU_RELEASE": "rc-test"}):
            response = self.client.get("/health")
        self.assertEqual(response.json, {"status": "ok", "release": "rc-test"})

    def test_operator_cannot_switch_into_a_training_profile(self):
        admin = self.client
        token = self.sign_in_as_admin(admin)
        with admin.session_transaction() as legacy:
            legacy.update(role="maker", maker="b")
        self.assertEqual(admin.get("/maker").status_code, 403)
        self.assertEqual(admin.get("/orders").status_code, 403)
        for role in ("buyer", "maker"):
            self.assertEqual(admin.post(f"/view/{role}", data={"csrf": token}).status_code, 403)
        self.assertEqual(admin.get("/studio").location, "/operator")
        self.assertNotIn(b'/view/', admin.get("/operator").data)
        with admin.session_transaction() as current:
            self.assertEqual(current["role"], "operator")
            self.assertNotIn("maker", current)

    def test_buyer_order_isolation(self):
        token = self.register()
        recipe = starter(self.rules())
        created = self.submit(self.client, json={"recipe": recipe, "route": "pickup"},
                                   headers={"X-CSRF-Token": token})
        self.assertEqual(created.status_code, 200)
        order_url = created.json["url"]
        other = web.app.test_client()
        self.register(other)
        response = other.get(order_url)
        self.assertEqual(response.status_code, 404)
        with other.session_transaction() as session:
            session["role"] = "operator"
        self.assertEqual(other.get(order_url).status_code, 404)

    def test_submission_key_reuses_first_unsaved_commission(self):
        token = self.register()
        recipe = starter(self.rules())
        payload = {"recipe": recipe, "route": "pickup", "submission_key": "attempt_0123456789abcd"}
        headers = {"X-CSRF-Token": token}
        payload = self.reviewed(self.client, payload, headers)
        first = self.client.post("/api/quote-requests", json=payload, headers=headers)
        second = self.client.post("/api/quote-requests", json=payload, headers=headers)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.json["url"], second.json["url"])
        different = dict(payload, submission_key="attempt_abcdefgh012345")
        third = self.submit(self.client, json=different, headers=headers)
        self.assertEqual(third.status_code, 200)
        self.assertNotEqual(first.json["url"], third.json["url"])

    def test_commission_moves_between_buyer_weaver_and_operations(self):
        token = self.register()
        recipe = starter(self.rules())
        created = self.submit(self.client, json={
            "recipe": recipe, "route": "pickup", "submission_key": "quote_test_0123456789",
        }, headers={"X-CSRF-Token": token})
        order_id = created.json["url"].rsplit("/", 1)[-1]
        with web.app.app_context(), s.write(web.db()):
            # Keep this compatibility test on an explicitly migrated legacy order.
            web.db().execute("UPDATE offers SET state='released' WHERE order_id=?", (order_id,))
            web.db().execute("UPDATE orders SET marketplace=0, state='review' WHERE id=?", (order_id,))
        self.assertEqual(self.client.post("/view/operator", data={"csrf": token}).status_code, 403)
        self.assertEqual(self.client.post(f"/orders/{order_id}/review", data={"csrf": token}).status_code, 403)
        admin = web.app.test_client()
        admin_token = self.sign_in_as_admin(admin)
        self.assertIn(order_id.encode(), admin.get("/operator").data)
        weaver = web.app.test_client()
        weaver_token = self.register(weaver, role="maker")
        reviewed = admin.post(f"/orders/{order_id}/review", data={"csrf": admin_token})
        self.assertEqual(reviewed.status_code, 302)
        with web.app.app_context():
            offer = s.live_offer(web.db(), order_id)
            maker_id, offer_id = offer["maker"], offer["id"]
        with weaver.session_transaction() as session:
            self.assertEqual(maker_id, session["account"])
        self.assertIn(order_id.encode(), weaver.get("/maker").data)
        another_weaver = web.app.test_client()
        another_token = self.register(another_weaver, role="maker")
        self.assertEqual(another_weaver.get(f"/orders/{order_id}").status_code, 404)
        self.assertEqual(another_weaver.post(f"/orders/{order_id}/accept", data={
            "csrf": another_token, "offer": offer_id,
        }).status_code, 404)
        accepted = weaver.post(f"/orders/{order_id}/accept", data={"csrf": weaver_token, "offer": offer_id})
        self.assertEqual(accepted.status_code, 302)
        quoted = admin.post(f"/orders/{order_id}/quote", data={
            "csrf": admin_token, "item": "35", "delivery": "0", "note": "",
        })
        self.assertEqual(quoted.status_code, 302)
        with web.app.app_context():
            quote = s.latest_quote(web.db(), order_id)
        parts = (quote["maker_payout"], quote["materials"], quote["packaging"], quote["coordination_fee"])
        self.assertTrue(all(part is not None for part in parts))
        self.assertEqual(sum(parts), quote["item"])
        self.assertEqual(quote["maker_payout"], offer["payout"])
        assent = self.client.post(f"/orders/{order_id}/assent", data={
            "csrf": token, "quote": quote["id"], "assent": "yes",
        })
        self.assertEqual(assent.status_code, 302)
        self.assertEqual(weaver.get(f"/orders/{order_id}/work-sheet").status_code, 200)
        for action in ("start", "finish"):
            self.assertEqual(weaver.post(f"/orders/{order_id}/{action}", data={"csrf": weaver_token}).status_code, 302)
        for action in ("quality_pass", "dispatch", "deliver"):
            response = admin.post(f"/orders/{order_id}/{action}", data={"csrf": admin_token, "inspection": "yes"})
            self.assertEqual(response.status_code, 302)
        self.assertIn(b"Received", self.client.get(f"/orders/{order_id}").data)

    def test_revision_requires_current_version(self):
        token = self.register()
        recipe = starter(self.rules())
        first = self.client.post("/api/designs", json={"recipe": recipe},
                                 headers={"X-CSRF-Token": token})
        self.assertEqual(first.status_code, 200)
        data = first.json
        changed = dict(recipe, inscription="A")
        second = self.client.post("/api/designs", json={"recipe": changed, "design": data["design"],
                                                         "version": data["version"]},
                                  headers={"X-CSRF-Token": token})
        self.assertEqual(second.status_code, 200)
        stale = self.client.post("/api/designs", json={"recipe": recipe, "design": data["design"],
                                                        "version": data["version"]},
                                 headers={"X-CSRF-Token": token})
        self.assertEqual(stale.status_code, 409)

    def test_concurrent_allocation_keeps_one_offer_per_weaver(self):
        path = os.path.join(_data.name, "allocation.sqlite")
        s.initialize(path)
        db = sqlite3.connect(path, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        s.ensure_workspace(db, "buyer")
        recipe = starter(s.current_rules(db))
        design_id, order_id = s.uid(), s.uid()
        with s.write(db):
            db.execute("INSERT INTO designs VALUES (?, ?, ?)", (design_id, "buyer", "resume" + design_id))
            db.execute("INSERT INTO revisions VALUES (?, 1, ?)", (design_id, __import__("design").encode(recipe)))
            db.execute("INSERT INTO orders (id,buyer,design,revision,route,state,created) VALUES (?,?,?,1,'pickup','eligible',?)",
                       (order_id, "buyer", design_id, s.now()))
        db.close()

        errors = []
        def allocate_once():
            connection = sqlite3.connect(path, isolation_level=None, timeout=10)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            try:
                with s.write(connection):
                    s.allocate(connection, order_id)
            except Exception as exc:  # surfaced below, not swallowed
                errors.append(exc)
            finally:
                connection.close()

        workers = [threading.Thread(target=allocate_once) for _ in range(2)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
        self.assertEqual(errors, [])
        with sqlite3.connect(path) as check:
            count = check.execute("SELECT count(*) FROM offers WHERE order_id=? AND state IN ('open','accepted','complete')",
                                  (order_id,)).fetchone()[0]
        self.assertEqual(count, 3)

    def allocation_fixture(self, filename, workspace):
        path = os.path.join(_data.name, filename)
        s.initialize(path)
        db = sqlite3.connect(path, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        s.ensure_workspace(db, workspace)
        return path, db

    def add_eligible_order(self, db, workspace):
        recipe = starter(s.workspace_rules_for(db, workspace))
        design_id, order_id = s.uid(), s.uid()
        db.execute("INSERT INTO designs VALUES (?, ?, ?)", (design_id, workspace, "resume" + design_id))
        db.execute("INSERT INTO revisions VALUES (?, 1, ?)", (design_id, __import__("design").encode(recipe)))
        db.execute("""INSERT INTO orders
            (id,buyer,design,revision,route,state,created) VALUES (?,?,?,1,'pickup','eligible',?)""",
                   (order_id, workspace, design_id, s.now()))
        return order_id

    def test_allocation_skips_incapable_makers_and_waitlists_if_none_qualify(self):
        path, db = self.allocation_fixture("capability.sqlite", "capability")
        try:
            db.execute("UPDATE workspace_makers SET skills='stripe' WHERE workspace=?", ("capability",))
            order_id = self.add_eligible_order(db, "capability")
            with s.write(db):
                s.allocate(db, order_id)
            self.assertEqual(s.order_row(db, order_id)["state"], "waitlisted")
            self.assertIsNone(s.live_offer(db, order_id))
        finally:
            db.close()

    def test_allocation_uses_workload_and_deterministic_ties(self):
        path, db = self.allocation_fixture("workload.sqlite", "workload")
        try:
            # Noura starts at 0/4 committed hours; the others start at 25%.
            for maker_id, capacity, baseline in (("a", 8, 2), ("b", 4, 0), ("c", 12, 3)):
                db.execute("UPDATE workspace_makers SET capacity=?, baseline=? WHERE workspace=? AND id=?",
                           (capacity, baseline, "workload", maker_id))
            chosen = []
            for _ in range(3):
                order_id = self.add_eligible_order(db, "workload")
                with s.write(db):
                    s.allocate(db, order_id)
                chosen.append([offer["maker"] for offer in db.execute(
                    "SELECT maker FROM offers WHERE order_id = ? ORDER BY rowid", (order_id,))])
            self.assertEqual(chosen, [["b", "a", "c"], ["b", "c", "a"], ["c", "a", "b"]])
        finally:
            db.close()

    def test_allocation_reaches_all_eligible_and_releases_expired_offer(self):
        path, db = self.allocation_fixture("ten-weavers.sqlite", "ranked-buyer")
        try:
            db.execute("INSERT INTO accounts (id,email,password_hash,locale,created,role) VALUES ('ranked-buyer','ranked@example.test','x','en',0,'buyer')")
            for index in range(12):
                maker = f"ranked-{index:02}"
                db.execute("INSERT INTO accounts (id,email,password_hash,locale,created,role) VALUES (?,?, 'x','en',0,'maker')",
                           (maker, f"{maker}@example.test"))
                db.execute("INSERT INTO makers VALUES (?, ?, 20, ?, 0, 0, 'diamond,chevron,stripe,step,woven_text', NULL)",
                           (maker, maker, index))
            order_id = self.add_eligible_order(db, "ranked-buyer")
            with s.write(db):
                s.allocate(db, order_id)
            selected = [row["maker"] for row in db.execute("SELECT maker FROM offers WHERE order_id = ? ORDER BY rowid", (order_id,))]
            self.assertEqual(selected, [f"ranked-{index:02}" for index in range(12)])
            with s.write(db):
                db.execute("UPDATE offers SET expires = ? WHERE order_id = ? AND maker = ?", (s.now() - 1, order_id, selected[0]))
                s.expire(db)
            open_makers = {row[0] for row in db.execute("SELECT maker FROM offers WHERE order_id = ? AND state = 'open'", (order_id,))}
            self.assertEqual(len(open_makers), 11)
            self.assertIn("ranked-10", open_makers)
            self.assertNotIn(selected[0], open_makers)
            self.assertEqual(s.order_row(db, order_id)["state"], "offer_open")
        finally:
            db.close()

    def test_fifo_restart_and_revalidation(self):
        buyer, maker = self.client, web.app.test_client()
        token = self.register(buyer)
        headers = {"X-CSRF-Token": token}
        urls = [self.submit(buyer, json={"recipe": starter(self.rules())}, headers=headers).json["url"]
                for _ in range(2)]
        first, second = [url.rsplit("/", 1)[1] for url in urls]
        self.assertIn(b"Finding a weaver", buyer.get(urls[0]).data)
        self.assertNotIn(b"Check availability", buyer.get("/orders").data)
        self.assertEqual(buyer.post(urls[0] + "/retry", data={"csrf": token}).status_code, 403)
        with web.app.app_context():
            self.assertTrue(s.scheduled_matching(web.db()))
            due = web.db().execute("SELECT due FROM matching_clock").fetchone()[0]
            self.assertLessEqual(due, s.now() + 3600)
        maker_token = self.register(maker, role="maker")
        with maker.session_transaction() as session:
            maker_id = session["account"]
        with web.app.app_context():
            web.db().execute("UPDATE makers SET capacity=1 WHERE id=?", (maker_id,))
            self.assertFalse(s.scheduled_matching(web.db()))
        # Reopen the DB after missing the due time, without any web requests.
        s.initialize(web.db_path)
        with web.app.app_context(), patch.object(s, "now", return_value=due + 60):
            db = web.db()
            self.assertTrue(s.scheduled_matching(db))
            self.assertFalse(s.scheduled_matching(db))
            hold = s.live_offer(db, first)
            self.assertEqual(hold["maker"], maker_id)
            self.assertIsNone(s.live_offer(db, second))
            with s.write(db):
                s.match_pending(db)
            self.assertEqual(db.execute("SELECT count(*) FROM offers").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT count(*) FROM events WHERE state='offer_open'").fetchone()[0], 1)
            db.execute("UPDATE makers SET skills='stripe,product:scarf' WHERE id=?", (maker_id,))
        form = {"csrf": maker_token, "offer": hold["id"]}
        self.assertEqual(maker.post(urls[0] + "/accept", data=form).status_code, 409)
        with web.app.app_context(), s.write(web.db()):
            db = web.db()
            s.match_pending(db)
            self.assertIsNone(s.live_offer(db, first))
            db.execute("UPDATE makers SET skills='stripe,diamond,product:bookmark' WHERE id=?", (maker_id,))
            s.match_pending(db)
            refreshed = s.live_offer(db, first)
            self.assertNotEqual(refreshed["id"], hold["id"])
        self.assertEqual(maker.post(urls[0] + "/accept", data=form).status_code, 409)
        form["offer"] = refreshed["id"]
        self.assertEqual(maker.post(urls[0] + "/decline", data=form).status_code, 302)
        with web.app.app_context():
            self.assertIsNone(s.live_offer(web.db(), first))
            self.assertEqual(s.live_offer(web.db(), second)["maker"], maker_id)
        self.assertNotIn(b"Matching activity", buyer.get(urls[0]).data)
        admin = web.app.test_client()
        self.sign_in_as_admin(admin)
        self.assertIn(b"Matching activity", admin.get(urls[0]).data)

    def test_multiple_weavers_can_chat_and_only_one_can_accept(self):
        path = os.path.join(_data.name, "multiple-weavers.sqlite")
        s.initialize(path)
        with patch.object(web, "db_path", path):
            with web.app.app_context():
                web.marketplace_services.initialize(web.db())
            buyer, first, second = (web.app.test_client() for _ in range(3))
            buyer_token = self.register(buyer)
            first_token = self.register(first, role="maker")
            second_token = self.register(second, role="maker")
            with first.session_transaction() as session:
                first_id = session["account"]
            with second.session_transaction() as session:
                second_id = session["account"]
            order_id = self.submit(buyer, json={"recipe": starter(self.rules())},
                                  headers={"X-CSRF-Token": buyer_token}).json["url"].rsplit("/", 1)[-1]
            with web.app.app_context():
                offers = {row["maker"]: row["id"] for row in web.db().execute(
                    "SELECT * FROM offers WHERE order_id=? AND state='open'", (order_id,))}
            self.assertEqual(set(offers), {first_id, second_id})
            for client, token in ((buyer, buyer_token), (first, first_token), (second, second_token)):
                self.assertNotIn(order_id[:8].upper().encode(), client.get('/messages').data)
                self.assertEqual(client.get(f"/orders/{order_id}/messages").status_code, 404)
                self.assertEqual(client.get(f"/orders/{order_id}/messages/events").status_code, 404)
                self.assertEqual(client.post(f"/orders/{order_id}/messages", data={"csrf": token, "message": "hello"}).status_code, 404)
            self.assertNotIn(b'Message your weaver', buyer.get(f'/orders/{order_id}').data)
            self.assertNotIn(b'Message customer', first.get(f'/orders/{order_id}').data)
            barrier = threading.Barrier(2)
            statuses = []
            def accept(client, token, maker_id):
                barrier.wait()
                statuses.append(client.post(f"/orders/{order_id}/accept", data={"csrf": token, "offer": offers[maker_id]}).status_code)
            workers = [threading.Thread(target=accept, args=args) for args in ((first, first_token, first_id), (second, second_token, second_id))]
            for worker in workers: worker.start()
            for worker in workers: worker.join()
            self.assertEqual(sorted(statuses), [302, 404])
            with web.app.app_context():
                states = [row[0] for row in web.db().execute("SELECT state FROM offers WHERE order_id=?", (order_id,))]
                winner_id = web.db().execute("SELECT maker FROM offers WHERE order_id=? AND state='accepted'", (order_id,)).fetchone()[0]
            self.assertEqual(sorted(states), ["accepted", "released"])
            winner, winner_token, loser = (first, first_token, second) if winner_id == first_id else (second, second_token, first)
            self.assertTrue(buyer.get("/messages/unread").json["action"])
            self.assertFalse(loser.get("/messages/unread").json["action"])
            with web.app.app_context():
                event = web.db().execute("SELECT MAX(id) FROM events WHERE order_id=?", (order_id,)).fetchone()[0]
            self.assertEqual(buyer.post("/notifications/read", data={
                "csrf": buyer_token, "kind": "event", "order": order_id, "item": event}).status_code, 303)
            self.assertFalse(buyer.get("/messages/unread").json["action"])
            for client in (buyer, winner):
                self.assertIn(order_id[:8].upper().encode(), client.get('/messages').data)
            self.assertNotIn(order_id[:8].upper().encode(), loser.get('/messages').data)
            self.assertEqual(winner.post(f'/orders/{order_id}/messages', data={'csrf': winner_token, 'message': 'Hello \U0001f44c'}).status_code, 303)
            self.assertTrue(buyer.get('/messages/unread').json['unread'])
            self.assertFalse(winner.get('/messages/unread').json['unread'])
            self.assertFalse(loser.get('/messages/unread').json['unread'])
            badge_stream = buyer.get('/messages/unread/events', buffered=False)
            self.assertIn(b'retry:', next(badge_stream.response))
            self.assertIn(b'event: unread\ndata: 1', next(badge_stream.response))
            badge_stream.close()
            self.assertIn('Hello \U0001f44c'.encode(), buyer.get(f'/orders/{order_id}/messages').data)
            self.assertFalse(buyer.get('/messages/unread').json['unread'])
            self.assertEqual(loser.get(f'/orders/{order_id}/messages').status_code, 404)
            self.assertEqual(loser.get(f'/orders/{order_id}/messages/events').status_code, 404)
            self.assertEqual(buyer.get(f'/orders/{order_id}/messages/events?after=bad').status_code, 400)
            stream = buyer.get(f'/orders/{order_id}/messages/events?maker={winner_id}&after=0', buffered=False)
            self.assertEqual(stream.mimetype, 'text/event-stream')
            self.assertEqual(stream.headers['X-Accel-Buffering'], 'no')
            self.assertIn(b'retry:', next(stream.response))
            self.assertIn(b'event: message-update', next(stream.response))
            stream.close()

    def test_initialize_adds_quote_component_migration(self):
        path = os.path.join(_data.name, "legacy.sqlite")
        with sqlite3.connect(path) as legacy:
            legacy.execute("""CREATE TABLE quotes (
                id TEXT PRIMARY KEY, order_id TEXT NOT NULL, version INTEGER NOT NULL,
                revision INTEGER NOT NULL, item INTEGER NOT NULL, delivery INTEGER NOT NULL,
                policy TEXT NOT NULL, issued INTEGER NOT NULL, expires INTEGER NOT NULL,
                note TEXT NOT NULL, UNIQUE (order_id, version))""")
        s.initialize(path)
        with sqlite3.connect(path) as migrated:
            names = {row[1] for row in migrated.execute("PRAGMA table_info(quotes)")}
        self.assertTrue({"maker_payout", "materials", "packaging", "coordination_fee"}.issubset(names))

    def test_migration_preserves_existing_account_ids_and_credentials(self):
        path = os.path.join(_data.name, "legacy-accounts.sqlite")
        with sqlite3.connect(path) as legacy:
            legacy.execute("""CREATE TABLE accounts (
                id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL, locale TEXT NOT NULL, created INTEGER NOT NULL)""")
            legacy.executemany("INSERT INTO accounts VALUES (?, ?, ?, ?, ?)", [
                ("old-account", "buyer@example.test", "old-hash", "ar", 1),
                ("admin-account", s.OPERATIONS_EMAIL, "admin-hash", "en", 2),
            ])
        s.initialize(path)
        with sqlite3.connect(path) as migrated:
            roles = migrated.execute("SELECT id, password_hash, role FROM accounts ORDER BY created").fetchall()
        self.assertEqual(roles, [("old-account", "old-hash", "buyer"), ("admin-account", "admin-hash", "operator")])

    def test_legacy_rules_are_copied_once_and_new_workspace_stays_at_base(self):
        path = os.path.join(_data.name, "workspace-migration.sqlite")
        s.initialize(path)
        with sqlite3.connect(path) as raw:
            raw.row_factory = sqlite3.Row
            raw.execute("INSERT INTO rules VALUES (2, ?)",
                        (__import__("design").encode({"version": 2, "max_bands": 4, "max_repeat": 4,
                                                       "max_colors": 3, "motifs": ["stripe"], "allow_text": False}),))
            raw.execute("INSERT INTO designs VALUES ('legacy-design','legacy-buyer','legacy-resume')")
            db = raw
            s.ensure_workspace(db, "legacy-buyer")
            s.ensure_workspace(db, "new-buyer")
            legacy_version = s.workspace_rules_for(db, "legacy-buyer")["version"]
            new_version = s.workspace_rules_for(db, "new-buyer")["version"]
            db.execute("INSERT INTO designs VALUES ('new-design','new-buyer','new-resume')")
            db.execute("INSERT INTO rules VALUES (3, ?)",
                        (__import__("design").encode({"version": 3, "max_bands": 3, "max_repeat": 3,
                                                       "max_colors": 2, "motifs": ["stripe"], "allow_text": False}),))
            s.ensure_workspace(db, "new-buyer")
            new_version_after_design = s.workspace_rules_for(db, "new-buyer")["version"]
            schema_version = db.execute("PRAGMA user_version").fetchone()[0]
        self.assertEqual((legacy_version, new_version, new_version_after_design), (2, 1, 1))
        self.assertEqual(schema_version, s.SCHEMA_VERSION)

    def test_workspace_settings_are_isolated(self):
        first, second = "workspace-a", "workspace-b"
        with web.app.app_context():
            with s.write(web.db()):
                s.ensure_workspace(web.db(), first)
                s.ensure_workspace(web.db(), second)
                web.db().execute("UPDATE workspace_makers SET capacity=12 WHERE workspace=? AND id='a'", (first,))
        with web.app.app_context():
            db = web.db()
            a = db.execute("SELECT capacity FROM workspace_makers WHERE workspace=? AND id='a'", (first,)).fetchone()[0]
            b = db.execute("SELECT capacity FROM workspace_makers WHERE workspace=? AND id='a'", (second,)).fetchone()[0]
        self.assertEqual((a, b), (12, 8))

    def test_international_shipping_is_quoted_and_reapproved_when_region_changes(self):
        buyer, weaver = web.app.test_client(), web.app.test_client()
        buyer_token = self.register(buyer)
        maker_token = self.register(weaver, role="maker")
        with weaver.session_transaction() as session:
            maker_id = session["account"]
        with web.app.app_context(), s.write(web.db()):
            web.db().execute("UPDATE makers SET paused = 1")
            web.db().execute("UPDATE makers SET paused = 0 WHERE id = ?", (maker_id,))
        sa = {"name": "Mona Ali", "phone_country": "AE", "phone": "0501234567",
              "city": "Riyadh", "line1": "Main St", "country": "SA"}
        gb = {**sa, "city": "London", "country": "GB", "postal": "SW1A 2AA"}
        payload = {"recipe": starter(self.rules(), "scarf"), "route": "international",
                   "address": sa, "shipping_region": "gulf"}
        headers = {"X-CSRF-Token": buyer_token}
        self.assertEqual(buyer.post('/api/quote-requests', json={**payload, 'shipping_region': 'invalid'}, headers=headers).status_code, 422)
        self.assertEqual(buyer.post('/api/quote-requests', json={**payload, 'address': ''}, headers=headers).status_code, 422)
        response = self.submit(buyer, json=payload, headers=headers)
        self.assertEqual(response.status_code, 200)
        order_id = response.json['url'].rsplit('/', 1)[-1]
        with web.app.app_context():
            offer = s.live_offer(web.db(), order_id)
            row = s.order_row(web.db(), order_id)
            self.assertEqual(row['shipping_region'], 'gulf')
            self.assertIn('Riyadh', row['delivery_address'])
        self.assertEqual(weaver.post(f'/orders/{order_id}/accept', data={'csrf': maker_token, 'offer': offer['id']}).status_code, 302)
        with web.app.app_context():
            quote = s.latest_quote(web.db(), order_id)
            from design import shipping_fee
            self.assertEqual(quote['delivery'], shipping_fee('international', quote['item'], 'gulf'))
        checkout = {'route': 'international', 'address': gb, 'shipping_region': 'world', 'quote': quote['id'], 'approved_total': quote['item'] + quote['delivery']}
        stale = buyer.post(f'/orders/{order_id}/checkout', json={**checkout, "quote": "stale"}, headers=headers)
        self.assertEqual(stale.json["state"], "approval_required")
        with web.app.app_context():
            self.assertEqual(s.order_row(web.db(), order_id)["shipping_region"], "gulf")
        changed = buyer.post(f'/orders/{order_id}/checkout', json=checkout, headers=headers)
        self.assertEqual(changed.json['state'], 'approval_required')
        self.assertEqual(changed.json['delivery'], shipping_fee('international', quote['item'], 'world'))
        paid = buyer.post(f'/orders/{order_id}/checkout', json={**checkout, 'quote': changed.json['quote'], 'approved_total': changed.json['total']}, headers=headers)
        self.assertEqual(paid.json['state'], 'ready')
        with web.app.app_context():
            row = s.order_row(web.db(), order_id)
            self.assertEqual(row['shipping_region'], 'world')
            self.assertIn('London\nSW1A 2AA', row['delivery_address'])

    def test_support_tickets_are_private_numbered_conversations(self):
        buyer, maker, stranger, admin = (web.app.test_client() for _ in range(4))
        buyer_token = self.register(buyer)
        maker_token = self.register(maker, role="maker")
        self.register(stranger)
        admin_token = self.sign_in_as_admin(admin)
        with maker.session_transaction() as session:
            maker_id = session['account']
        with web.app.app_context(), s.write(web.db()):
            web.db().execute('UPDATE makers SET paused=1')
            web.db().execute('UPDATE makers SET paused=0 WHERE id=?', (maker_id,))
        order = self.submit(buyer, json={'recipe': starter(self.rules())}, headers={'X-CSRF-Token': buyer_token}).json['url'].rsplit('/', 1)[-1]
        with web.app.app_context():
            offer_id = s.live_offer(web.db(), order, maker_id)['id']
        maker.post(f'/orders/{order}/accept', data={'csrf': maker_token, 'offer': offer_id})
        created = buyer.post(f'/orders/{order}/support', data={'csrf': buyer_token, 'description': 'Please help'})
        self.assertEqual(created.status_code, 303)
        ticket = created.location
        self.assertIn('/support/', ticket)
        number = int(ticket.rsplit('/', 1)[-1])
        page = buyer.get(ticket)
        self.assertIn(f'#{number:06d}'.encode(), page.data)
        self.assertEqual(stranger.get(ticket).status_code, 404)
        self.assertEqual(maker.get(ticket).status_code, 404)
        self.assertTrue(admin.get('/messages/unread').json['unread'])
        self.assertEqual(admin.get(ticket).status_code, 200)
        self.assertFalse(admin.get('/messages/unread').json['unread'])
        self.assertEqual(admin.post(ticket, data={'csrf': admin_token, 'message': 'We can help.'}).status_code, 303)
        self.assertTrue(buyer.get('/messages/unread').json['unread'])
        self.assertIn(b'We can help.', buyer.get(ticket).data)
        self.assertFalse(buyer.get('/messages/unread').json['unread'])
        stream = buyer.get(ticket + '/events?after=0', buffered=False)
        self.assertIn(b'retry:', next(stream.response))
        self.assertIn(b'event: message-update', next(stream.response))
        stream.close()
        self.assertEqual(admin.post(f'/operator/support/{number}/resolve', data={'csrf': admin_token}).status_code, 303)
        self.assertEqual(buyer.post(ticket, data={'csrf': buyer_token, 'message': 'One more question'}).status_code, 303)
        with web.app.app_context():
            self.assertIsNone(web.db().execute('SELECT resolved FROM market_cases WHERE id=?', (number,)).fetchone()[0])
        self.assertTrue(admin.get('/messages/unread').json['unread'])

    def test_work_preferences_restrict_matches_without_changing_other_makers(self):
        buyer_token = self.register()
        maker = web.app.test_client()
        token = self.register(maker, role="maker")
        with maker.session_transaction() as session:
            maker_id = session["account"]
        with self.client.session_transaction() as session:
            buyer_id = session["account"]
        path = "/maker/preferences"
        self.assertEqual(self.client.post(path, data={"csrf": buyer_token}).status_code, 403)
        self.assertEqual(maker.post(path, data={"csrf": token, "products": "scarf",
                                               "skills": ["diamond", "chevron"]}).status_code, 303)
        self.assertEqual(maker.get("/maker").status_code, 200)
        with web.app.app_context(), s.write(web.db()):
            db = web.db()
            self.assertEqual(db.execute("SELECT skills FROM makers WHERE id=?", (maker_id,)).fetchone()[0],
                             "chevron,diamond,product:scarf")
            order_id = self.add_eligible_order(db, buyer_id)
            s.allocate(db, order_id)
            self.assertIsNone(s.live_offer(db, order_id, maker_id))

    def test_weaver_inspection_is_private_advisory_and_tracks_latest_photo(self):
        from io import BytesIO
        from PIL import Image

        self.register()
        weaver = web.app.test_client()
        token = self.register(weaver, role="maker")
        other = web.app.test_client()
        self.register(other, role="maker")
        with self.client.session_transaction() as session:
            buyer_id = session["buyer"]
        with weaver.session_transaction() as session:
            maker_id = session["account"]
        with web.app.app_context(), s.write(web.db()):
            c = web.db()
            order_id = self.add_eligible_order(c, buyer_id)
            design = s.order_row(c, order_id)["design"]
            c.execute("INSERT INTO revisions VALUES (?, 2, ?)", (design, encode(starter(self.rules(), "dress"))))
            c.execute("UPDATE orders SET state='weaving', marketplace=1 WHERE id=?", (order_id,))
            c.execute("INSERT INTO offers VALUES (?, ?, ?, 1, 'accepted', ?, ?, 4, 10000)",
                      (s.uid(), order_id, maker_id, s.now(), s.now() + 3600))
        url = f"/orders/{order_id}"
        panel = url + "/inspection"

        def upload(colour, **fields):
            image = BytesIO()
            Image.new("RGB", (24, 24), colour).save(image, "PNG")
            image.seek(0)
            response = weaver.post(url + "/photo", data={"csrf": token, "photo": (image, "piece.png"), **fields})
            self.assertEqual(response.status_code, 303)

        for invalid, expected_status in ((b"not an image", 400), (b"x" * (4 * 1024 * 1024 + 1), 413)):
            response = weaver.post(url + "/photo", data={"csrf": token, "photo": (BytesIO(invalid), "photo.png")})
            self.assertEqual(response.status_code, expected_status)
        self.assertEqual(weaver.get(panel).status_code, 404)
        start_job = inspection.start

        def run_job(call, result):
            with patch("inspection.threading.Thread") as thread, patch("inspection.compare", side_effect=result):
                start_job(*call.args)
                thread.call_args.kwargs["target"]()

        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-only"}), patch("inspection.start") as launch:
            upload("blue", manual_only="yes")
            launch.assert_not_called()
            self.assertIn(b"Manual checks selected", weaver.get(panel).data)
            self.assertEqual(self.client.get(url + "/photo").status_code, 404)
            self.assertIn("no-store", weaver.get(url + "/photo").headers["Cache-Control"])
            upload("green")
            upload("green")
            self.assertEqual(launch.call_count, 1)
            upload("red")
            old, current = launch.call_args_list
            self.assertEqual(current.args[4]["product"], "bookmark")
            run_job(old, TimeoutError())
            self.assertIn(b'data-poll=', weaver.get(panel).data)
            run_job(current, TimeoutError())
            self.assertIn(b'AI comparison is unavailable', weaver.get(panel).data)
            self.assertEqual(weaver.get(url + "/photo").status_code, 200)
            with web.app.app_context():
                digest = web.db().execute("SELECT photo_hash FROM textile_inspections WHERE order_id=?",
                                          (order_id,)).fetchone()[0]
            retry = panel + "/retry"
            self.assertEqual(self.client.post(retry, data={"csrf": self.csrf()}).status_code, 403)
            self.assertEqual(other.post(retry, data={"csrf": self.csrf(other)}).status_code, 404)
            self.assertEqual(weaver.post(retry, data={"csrf": token, "photo_version": "stale"}).status_code, 409)
            for _ in range(2):
                self.assertEqual(weaver.post(retry, data={"csrf": token, "photo_version": digest}).status_code, 303)
            self.assertEqual(launch.call_count, 3)
            self.assertEqual(launch.call_args.args[5], current.args[5])
            findings = {key: dict(status="consistent", en="", ar="") for key in inspection.CHECKS}
            findings["edges"] = dict(status="review", en="Check the lower edge.", ar="تحققي من الحافة.")
            run_job(launch.call_args, [findings])
            upload("red")
            self.assertEqual(launch.call_count, 3)
        self.assertIn(b"Check the lower edge.", weaver.get(panel).data)
        self.assertIn(b"Review suggested", weaver.get(url).data)
        self.assertEqual(self.client.get(panel).status_code, 403)
        self.assertEqual(other.get(panel).status_code, 404)
        self.assertNotIn(b"Check the lower edge.", self.client.get(url).data)
        with web.app.app_context():
            self.assertEqual(s.order_row(web.db(), order_id)["state"], "weaving")
        checks = {key: "yes" for key in ("check_colors", "check_dimensions", "check_personalization", "check_finish")}
        weaver.post(url + "/finish", data={"csrf": token, **checks})
        with web.app.app_context():
            self.assertEqual(s.order_row(web.db(), order_id)["state"], "ready_handover")

    def test_timeline_missing_audit_and_cancel(self):
        token = self.register()
        submitted = self.submit(self.client, {"recipe": starter(self.rules()), "route": "pickup"},
                                {"X-CSRF-Token": token})
        url = submitted.json["url"]
        with web.app.app_context(), s.write(web.db()):
            web.db().execute("DELETE FROM events WHERE order_id=?", (url.rsplit("/", 1)[-1],))
        page = self.client.get(url).data
        self.assertIn(b"Commission requested", page)
        self.assertIn(b"Confirm cancellation", page)
        for code in (302, 409):
            self.assertEqual(self.client.post(url + "/cancel", data={"csrf": token}).status_code, code)
        closed = self.client.get(url).data
        self.assertEqual(closed.count(b"Commission canceled"), 1)
        self.assertNotIn(b"Confirm cancellation", closed)

    def test_pickup_one_tap_checkout_and_legacy_receipts(self):
        """Exercise request, maker acceptance, demo purchase, completion and pickup."""
        buyer = web.app.test_client()
        weaver = web.app.test_client()
        with web.app.app_context(), s.write(web.db()):
            web.db().execute("UPDATE makers SET paused = 1")

        buyer_token = self.register(buyer)
        maker_token = self.register(weaver, role="maker")
        with weaver.session_transaction() as session:
            maker_id = session["account"]
        with web.app.app_context(), s.write(web.db()):
            web.db().execute("UPDATE makers SET paused = 1")
            web.db().execute("UPDATE makers SET paused = 0 WHERE id = ?", (maker_id,))

        recipe = starter(self.rules(), "bookmark")
        recipe["inscription"] = "Amna"
        submitted = self.submit(buyer, json={"recipe": recipe, "route": "pickup"},
                               headers={"X-CSRF-Token": buyer_token})
        self.assertEqual(submitted.status_code, 200, submitted.get_data(as_text=True))
        order_url = submitted.json["url"]
        order_id = order_url.rsplit("/", 1)[-1]
        with web.app.app_context():
            offer = s.live_offer(web.db(), order_id)
            self.assertIsNotNone(offer)
            self.assertEqual(offer["maker"], maker_id)
            offer_id = offer["id"]
            self.assertEqual(s.order_row(web.db(), order_id)["state"], "offer_open")

        self.assertEqual(weaver.post(f"/orders/{order_id}/accept",
                                    data={"csrf": maker_token, "offer": offer_id}).status_code, 302)
        self.assertEqual(buyer.post(f"/orders/{order_id}/messages",
                                    data={"csrf": buyer_token, "message": "Please use the blue yarn."}).status_code, 303)
        self.assertEqual(weaver.post(f"/orders/{order_id}/messages",
                                     data={"csrf": maker_token, "message": "I can make that design."}).status_code, 303)
        self.assertIn(b"Please use the blue yarn", weaver.get(f"/orders/{order_id}/messages").data)
        self.assertIn(b"I can make that design", buyer.get(f"/orders/{order_id}/messages").data)

        with web.app.app_context():
            self.assertEqual(s.order_row(web.db(), order_id)["state"], "checkout_ready")

        checkout = buyer.post(f"/orders/{order_id}/checkout",
                              json={"route": "pickup"},
                              headers={"X-CSRF-Token": buyer_token})
        self.assertEqual(checkout.status_code, 200, checkout.get_data(as_text=True))
        self.assertEqual(checkout.json["state"], "approval_required")
        purchase = buyer.post(f"/orders/{order_id}/checkout", json={
            "route": "pickup", "quote": checkout.json["quote"],
            "approved_total": checkout.json["total"],
        }, headers={"X-CSRF-Token": buyer_token})
        self.assertEqual(purchase.status_code, 200, purchase.get_data(as_text=True))
        self.assertEqual(purchase.json["state"], "ready")
        self.assertNotIn("reference", purchase.json)
        self.assertEqual(buyer.post(f"/orders/{order_id}/checkout", json={"payment_result":"success"},
                                    headers={"X-CSRF-Token": buyer_token}).status_code, 400)
        for actor, token in ((buyer, buyer_token), (weaver, maker_token)):
            self.assertEqual(actor.post(f"/orders/{order_id}/record_receipt", data={
                "csrf": token, "quote": checkout.json["quote"], "amount": checkout.json["total"],
                "verified": "yes"}).status_code, 403)
        duplicate = buyer.post(f"/orders/{order_id}/checkout", json={
            "route": "pickup", "quote": "ignored", "approved_total": 1,
        }, headers={"X-CSRF-Token": buyer_token})
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(duplicate.json["state"], "ready")
        self.assertIn(b"Ready to weave", buyer.get(order_url).data)
        # The previous build persisted simulated successes. They cannot serve
        # as evidence of settlement or silently authorize new production work.
        with web.app.app_context(), s.write(web.db()):
            web.db().execute("UPDATE orders SET state='paid',payment_state='success' WHERE id=?", (order_id,))
        page = buyer.get(order_url).data
        self.assertIn(b">Pay</button>", page)
        self.assertNotIn(b"Contact Studio support", page)
        self.assertNotIn(b"No verified payment", page)
        self.assertEqual(buyer.post(order_url + "/checkout", data={
            "csrf": buyer_token, "quote": checkout.json["quote"], "approved_total": checkout.json["total"]
        }).status_code, 302)
        self.assertIn(b"Ready to weave", buyer.get(order_url).data)
        with web.app.app_context(), s.write(web.db()):
            web.db().execute("UPDATE orders SET state='payment_pending',payment_state='pending' WHERE id=?", (order_id,))
        self.assertEqual(weaver.post(f"/orders/{order_id}/start", data={"csrf": maker_token}).status_code, 409)
        self.record_external_payment(order_id, checkout.json["quote"], checkout.json["total"])
        order_page = buyer.get(order_url).get_data(as_text=True)
        self.assertIn("Order confirmed", order_page)
        self.assertNotIn("Follow your textile’s progress here", order_page)
        with web.app.app_context(), s.write(web.db()):
            web.db().execute("UPDATE orders SET payment_reference = ? WHERE id = ?", ("DEMO-OLD123", order_id))
        self.assertNotIn("OLD123", buyer.get(order_url).get_data(as_text=True))
        self.assertNotIn("DEMO-OLD123", buyer.get(order_url).get_data(as_text=True))
        with web.app.app_context():
            self.assertEqual(web.db().execute("SELECT COUNT(*) FROM demo_payments WHERE order_id=? AND result='success'",
                                              (order_id,)).fetchone()[0], 0)
            self.assertEqual(s.order_row(web.db(), order_id)["state"], "paid")

        self.assertEqual(weaver.post(f"/orders/{order_id}/start", data={"csrf": maker_token}).status_code, 302)
        empty_photo = weaver.post(f"/orders/{order_id}/photo", data={"csrf": maker_token}, content_type="multipart/form-data")
        self.assertEqual(empty_photo.status_code, 400)
        self.assertIn(b'id="photo-error"', empty_photo.data)
        checks = {key: "yes" for key in ("check_colors", "check_dimensions", "check_personalization", "check_finish")}
        no_photo = weaver.post(f"/orders/{order_id}/finish", data={"csrf": maker_token, **checks}, follow_redirects=True)
        self.assertIn(b'Add a finished piece photo before marking your work complete', no_photo.data)
        with web.app.app_context():
            self.assertEqual(s.order_row(web.db(), order_id)["state"], "weaving")
        from io import BytesIO
        from PIL import Image
        image = BytesIO()
        Image.new("RGB", (24, 24), "#8a4d32").save(image, "PNG")
        image.seek(0)
        uploaded = weaver.post(f"/orders/{order_id}/photo", data={
            "csrf": maker_token, "photo": (image, "finished.png")
        }, content_type="multipart/form-data")
        self.assertEqual(uploaded.status_code, 303)
        self.assertEqual(weaver.get(f"/orders/{order_id}/photo").status_code, 200)
        self.assertIn(b"AI comparison is unavailable", weaver.get(order_url).data)
        checks = {key: "yes" for key in ("check_colors", "check_dimensions", "check_personalization", "check_finish")}
        finished = weaver.post(f"/orders/{order_id}/finish", data={"csrf": maker_token, **checks})
        self.assertEqual(finished.status_code, 302, finished.get_data(as_text=True))
        with web.app.app_context():
            self.assertEqual(s.order_row(web.db(), order_id)["state"], "ready_handover")
        self.assertEqual(weaver.post(f"/orders/{order_id}/handover", data={"csrf": maker_token}).status_code, 302)
        with web.app.app_context():
            self.assertEqual(s.order_row(web.db(), order_id)["state"], "ready_pickup")
        pickup_page = buyer.get(order_url).data
        self.assertIn(b'id="checkout-grand-total"', pickup_page)
        self.assertIn(b'aria-current="step"', pickup_page)
        self.assertEqual(buyer.post(f"/orders/{order_id}/confirm_pickup", data={"csrf": buyer_token}).status_code, 302)
        review_page = buyer.get(order_url).get_data(as_text=True)
        self.assertEqual(review_page.count('type="radio" name="rating"'), 5)
        self.assertEqual(buyer.post(f"/orders/{order_id}/rating", data={"csrf": buyer_token, "rating": "4", "comment": "Lovely"}).status_code, 303)
        with web.app.app_context():
            self.assertEqual(web.db().execute('SELECT rating FROM market_reviews WHERE order_id=?', (order_id,)).fetchone()[0], 4)
        with web.app.app_context():
            self.assertEqual(s.order_row(web.db(), order_id)["state"], "delivered")
            self.assertEqual(web.db().execute("SELECT COUNT(*) FROM earnings_credit WHERE order_id=?", (order_id,)).fetchone()[0], 1)
            self.assertEqual(web.db().execute("SELECT COUNT(*) FROM market_photos WHERE order_id=?", (order_id,)).fetchone()[0], 1)
            token = web.db().execute("SELECT token FROM records WHERE order_id=?", (order_id,)).fetchone()[0]
        visitor = web.app.test_client()
        passport = visitor.get(f"/verify/{token}").data
        self.assertEqual(visitor.get(f"/verify/{token}/qr").status_code, 200)
        self.assertNotIn(b"inscription_band", passport)
        self.assertIn(b'data-pattern-source="record-weave"', passport)
        self.assertIn(b'data-print', passport)
        self.assertNotIn(b'onclick=', passport)
        self.assertNotIn(b'Amna', passport)
        with web.app.app_context(), s.write(web.db()):
            web.db().execute("UPDATE records SET revoked = 1 WHERE token = ?", (token,))
        withdrawn = visitor.get(f"/verify/{token}").data
        self.assertIn(b'Record withdrawn', withdrawn)
        self.assertNotIn(b'record-weave', withdrawn)
        self.assertNotIn(b'data-copy-record', withdrawn)
        self.assertNotIn(b'data-pattern-source', withdrawn)
        self.assertEqual(visitor.get(f"/verify/{token}/qr").status_code, 410)
        self.assertEqual(buyer.get(order_url).status_code, 200)
        self.assertEqual(buyer.get("/operator").status_code, 403)
        self.assertEqual(weaver.get("/operator").status_code, 403)

    def test_uae_delivery_lifecycle_and_duplicate_delivery_event(self):
        buyer = web.app.test_client()
        weaver = web.app.test_client()
        with web.app.app_context(), s.write(web.db()):
            web.db().execute("UPDATE makers SET paused = 1")
        buyer_token = self.register(buyer)
        maker_token = self.register(weaver, role="maker")
        with weaver.session_transaction() as session:
            maker_id = session["account"]
        with web.app.app_context(), s.write(web.db()):
            web.db().execute("UPDATE makers SET paused = 1")
            web.db().execute("UPDATE makers SET paused = 0 WHERE id=?", (maker_id,))
        missing_address = buyer.post("/api/quote-requests", json={
            "recipe": starter(self.rules(), "scarf"), "route": "uae",
        }, headers={"X-CSRF-Token": buyer_token})
        self.assertEqual(missing_address.status_code, 422)
        submitted = self.submit(buyer, json={
            "recipe": starter(self.rules(), "scarf"), "route": "uae", "address": {
                "name": "Mona Ali", "phone_country": "AE", "phone": "0501234567",
                "city": "Al Dhafra", "emirate": "AE-AZ", "area": "Liwa", "street": "Main", "building": "5"},
        }, headers={"X-CSRF-Token": buyer_token})
        self.assertEqual(submitted.status_code, 200, submitted.get_data(as_text=True))
        order_id = submitted.json["url"].rsplit("/", 1)[-1]
        with web.app.app_context():
            address = s.order_row(web.db(), order_id)["delivery_address"]
            self.assertIn("Al Dhafra", address)
            self.assertIn("Abu Dhabi", address)
            self.assertIn("+971501234567", address)
            offer = s.live_offer(web.db(), order_id)
        self.assertEqual(weaver.post(f"/orders/{order_id}/accept", data={
            "csrf": maker_token, "offer": offer["id"],
        }).status_code, 302)
        approval = buyer.post(f"/orders/{order_id}/checkout", json={
        }, headers={"X-CSRF-Token": buyer_token})
        self.assertEqual(approval.json["state"], "approval_required")
        revision = {"csrf": maker_token, "item": "170", "quote": approval.json["quote"], "note": "Custom finish"}
        revise_url = f"/orders/{order_id}/revise-price"
        self.assertEqual(buyer.post(revise_url, data={**revision, "csrf": buyer_token}).status_code, 403)
        self.assertEqual(weaver.post(revise_url, data=revision).status_code, 303)
        self.assertEqual(weaver.post(revise_url, data=revision).status_code, 409)
        approval = buyer.post(f"/orders/{order_id}/checkout", json={
            "quote": approval.json["quote"], "approved_total": approval.json["total"]
        }, headers={"X-CSRF-Token": buyer_token})
        self.assertEqual(approval.json["state"], "approval_required")
        self.assertEqual(approval.json["item"], 17000)
        purchase = buyer.post(f"/orders/{order_id}/checkout", json={
            "quote": approval.json["quote"], "approved_total": approval.json["total"],
        }, headers={"X-CSRF-Token": buyer_token})
        self.assertEqual(purchase.json["state"], "ready")
        with web.app.app_context():
            self.assertEqual(s.order_row(web.db(), order_id)["payment_state"], "not_collected")
            self.assertIsNone(web.db().execute("SELECT 1 FROM payment_receipts WHERE order_id=?", (order_id,)).fetchone())
        self.assertEqual(weaver.post(f"/orders/{order_id}/start", data={"csrf": maker_token}).status_code, 302)
        from io import BytesIO
        from PIL import Image
        image = BytesIO()
        Image.new("RGB", (24, 24), "#8a4d32").save(image, "PNG")
        image.seek(0)
        self.assertEqual(weaver.post(f"/orders/{order_id}/photo", data={
            "csrf": maker_token, "photo": (image, "finished.png")
        }, content_type="multipart/form-data").status_code, 303)
        checks = {key: "yes" for key in ("check_colors", "check_dimensions", "check_personalization", "check_finish")}
        self.assertEqual(weaver.post(f"/orders/{order_id}/finish", data={
            "csrf": maker_token, **checks,
        }).status_code, 302)
        handover = f"/orders/{order_id}/handover"
        self.assertEqual(weaver.post(handover, data={"csrf": maker_token}).status_code, 422)
        self.assertEqual(weaver.post(handover, data={
            "csrf": maker_token, "carrier": "QA Carrier", "tracking": "QA-0123"
        }).status_code, 302)
        with web.app.app_context():
            row = s.order_row(web.db(), order_id)
            self.assertEqual(row["state"], "dispatched")
            self.assertEqual(row["carrier"], "QA Carrier")
            self.assertEqual(row["shipment_reference"], "QA-0123")
        issue = f"/orders/{order_id}/fulfilment/"
        self.assertEqual(buyer.post(issue+"report", data={"csrf": buyer_token, "note": "Delayed"}).status_code, 303)
        self.assertEqual(buyer.post(issue+"resolve", data={"csrf": buyer_token, "note": "Resolved"}).status_code, 403)
        self.assertEqual(buyer.post(f"/orders/{order_id}/confirm_delivery", data={"csrf": buyer_token}).status_code, 409)
        admin = web.app.test_client()
        token = self.sign_in_as_admin(admin)
        self.assertIn(b'data-state="handover_hold"', admin.get("/operator").data)
        self.assertIn(b'Delayed', admin.get(f"/orders/{order_id}").data)
        self.assertEqual(admin.post(issue+"resolve", data={"csrf": token, "note": "Located parcel"}).status_code, 303)
        self.assertEqual(admin.post(f"/orders/{order_id}/deliver", data={"csrf": token}).status_code, 409)
        delivered = buyer.post(f"/orders/{order_id}/confirm_delivery", data={"csrf": buyer_token})
        self.assertEqual(delivered.status_code, 302)
        self.assertEqual(buyer.post(f"/orders/{order_id}/confirm_delivery", data={"csrf": buyer_token}).status_code, 409)
        timeline = buyer.get(submitted.json["url"]).get_data(as_text=True).split('id="commission-timeline">Timeline')[1]
        milestones = ["Commission requested", "Matching started", "Weaver accepted", "Quote sent",
                      "Quote revised", "Quote approved", "Making started", "Finishing checks completed",
                      "Dispatched", "Handover paused", "Handover resumed", "Receipt confirmed"]
        for label in milestones:
            self.assertEqual(timeline.count(label), 1, label)
        self.assertEqual(sorted(milestones, key=timeline.index), milestones)
        self.assertNotIn("Payment received", timeline)
        self.assertNotIn("Located parcel", timeline)
        with web.app.app_context():
            self.assertEqual(s.order_row(web.db(), order_id)["state"], "delivered")
            self.assertEqual(web.db().execute("SELECT COUNT(*) FROM earnings_credit WHERE order_id=?", (order_id,)).fetchone()[0], 1)
        self.assertEqual(buyer.get("/operator").status_code, 403)


if __name__ == "__main__":
    unittest.main()
