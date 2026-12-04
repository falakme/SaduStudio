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
import store as s  # noqa: E402
from design import encode, starter  # noqa: E402


class BackendTests(unittest.TestCase):
    def setUp(self):
        web.app.config.update(TESTING=True)
        self.client = web.app.test_client()

    def rules(self):
        with web.app.app_context():
            return s.current_rules(web.db())

    def csrf(self, client=None):
        client = client or self.client
        client.get("/studio")
        with client.session_transaction() as session:
            return session["csrf"]

    def register(self, client=None, email=None):
        client = client or self.client
        email = email or f"{s.uid()}@example.test"
        response = client.post("/sign-in", data={
            "csrf": self.csrf(client), "email": email, "password": "woven-demo-pass",
        })
        self.assertEqual(response.status_code, 302)
        return self.csrf(client)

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
        response = self.client.post("/api/quote-requests", json={"recipe": starter(self.rules()), "route": "pickup"},
                                    headers={"X-CSRF-Token": token})
        self.assertEqual(response.status_code, 200)
        order_url = response.json["url"]

        with web.app.app_context():
            saved = web.db().execute("SELECT password_hash FROM accounts WHERE email = ?", (email,)).fetchone()
            self.assertNotEqual(saved["password_hash"], "woven-demo-pass")

        other = web.app.test_client()
        self.assertEqual(other.get("/register?next=/orders").location, "/sign-in?next=/orders")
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
        self.assertIn(b"Saved designs", other.get("/account").data)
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

    def test_health_reports_release(self):
        with patch.dict(os.environ, {"SADU_RELEASE": "rc-test"}):
            response = self.client.get("/health")
        self.assertEqual(response.json, {"status": "ok", "release": "rc-test"})

    def test_buyer_order_isolation(self):
        token = self.register()
        recipe = starter(self.rules())
        created = self.client.post("/api/quote-requests", json={"recipe": recipe, "route": "pickup"},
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
        first = self.client.post("/api/quote-requests", json=payload, headers=headers)
        second = self.client.post("/api/quote-requests", json=payload, headers=headers)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.json["url"], second.json["url"])
        different = dict(payload, submission_key="attempt_abcdefgh012345")
        third = self.client.post("/api/quote-requests", json=different, headers=headers)
        self.assertEqual(third.status_code, 200)
        self.assertNotEqual(first.json["url"], third.json["url"])

    def test_quote_snapshots_compensation_components(self):
        token = self.register()
        recipe = starter(self.rules())
        created = self.client.post("/api/quote-requests", json={
            "recipe": recipe, "route": "pickup", "submission_key": "quote_test_0123456789",
        }, headers={"X-CSRF-Token": token})
        order_id = created.json["url"].rsplit("/", 1)[-1]
        self.client.post("/view/operator", data={"csrf": token})
        reviewed = self.client.post(f"/orders/{order_id}/review", data={"csrf": token})
        self.assertEqual(reviewed.status_code, 302)
        with web.app.app_context():
            offer = s.live_offer(web.db(), order_id)
            maker_id, offer_id = offer["maker"], offer["id"]
        self.client.post("/view/maker", data={"csrf": token, "maker": maker_id})
        accepted = self.client.post(f"/orders/{order_id}/accept", data={"csrf": token, "offer": offer_id})
        self.assertEqual(accepted.status_code, 302)
        self.client.post("/view/operator", data={"csrf": token})
        quoted = self.client.post(f"/orders/{order_id}/quote", data={
            "csrf": token, "item": "35", "delivery": "0", "note": "",
        })
        self.assertEqual(quoted.status_code, 302)
        with web.app.app_context():
            quote = s.latest_quote(web.db(), order_id)
        parts = (quote["maker_payout"], quote["materials"], quote["packaging"], quote["coordination_fee"])
        self.assertTrue(all(part is not None for part in parts))
        self.assertEqual(sum(parts), quote["item"])
        self.assertEqual(quote["maker_payout"], offer["payout"])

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

    def test_concurrent_allocation_keeps_one_live_offer(self):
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
        self.assertEqual(count, 1)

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
                chosen.append(s.live_offer(db, order_id)["maker"])
            self.assertEqual(chosen, ["b", "a", "c"])
        finally:
            db.close()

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


if __name__ == "__main__":
    unittest.main()
