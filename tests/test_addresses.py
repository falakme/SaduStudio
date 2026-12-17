"""Isolated address normalization and buyer access checks."""
import os
import tempfile
import unittest
from unittest.mock import patch

from flask import Flask, g, session

import store
from addresses import COUNTRIES, PHONE_CODES, EMIRATES, init_addresses, parse_delivery, validate_delivery
from design import DesignError


UAE = {"route": "uae", "address": {
    "name": "ليلى O’Shea", "emirate": "AE-AZ", "city": "Al Ain", "area": "Hili",
    "street": "شارع النخيل", "building": "Villa 7", "phone": "050 123 4567", "phone_country": "AE",
}}
ABROAD = {"name": "François", "city": "London", "line1": "10 Downing Street",
          "phone": "+971 50 123 4567", "phone_country": "GB"}


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, SADU_SHIPPING_COUNTRIES="SA,GB,US,CA"))

    def test_emirates_free_form_locality_and_no_postcode(self):
        self.assertEqual(len(EMIRATES), 7)
        for code in EMIRATES:
            route, snapshot, region = parse_delivery({
                **UAE, "address": {**UAE["address"], "emirate": code, "city": "الظفرة"}})
            self.assertEqual((route, region), ("uae", None))
            self.assertIn("ليلى O’Shea", snapshot)
            self.assertIn("+971501234567", snapshot)
            self.assertIn("الظفرة", snapshot)
        self.assertEqual(parse_delivery({**UAE, "route": "pickup"}), ("pickup", "", None))

    def test_destinations_and_regional_pricing(self):
        for code, state, postal in [("US", "US-CA", "94103"), ("CA", "CA-ON", "K1A 0B1"),
                                    ("GB", "", "sw1a 2aa"), ("SA", "", "")]:
            payload = {"route": "international", "shipping_region": "gulf", "address":
                       {**ABROAD, "country": code, "state": state, "postal": postal}}
            _, snapshot, region = parse_delivery(payload)
            self.assertEqual(region, "gulf" if code == "SA" else "world")
            self.assertIn("+971501234567", snapshot)
            self.assertIn(postal.upper(), snapshot)
            payload["address"]["postal"] = "123"
            self.assertIn("postal", validate_delivery(payload)[1])
        os.environ["SADU_SHIPPING_COUNTRIES"] = ""
        with self.assertRaises(DesignError):
            parse_delivery({"route": "international", "address": {**ABROAD, "country": "SA"}})

    def test_country_catalog_and_independent_contact(self):
        self.assertEqual(len(set(COUNTRIES)), 249)
        self.assertTrue({"AX", "AQ", "PS", "TF", "AE", "SX"}.issubset(COUNTRIES))
        self.assertEqual(PHONE_CODES["US"], PHONE_CODES["CA"])
        self.assertEqual(PHONE_CODES["GB"], PHONE_CODES["JE"])
        data, errors = validate_delivery({**UAE, "address": {
            **UAE["address"], "phone_country": "CA", "phone": "(416) 555-0152"}})
        self.assertFalse(errors)
        self.assertEqual(data["phone"], "+14165550152")
        self.assertEqual(data["phone_country"], "CA")
        self.assertEqual(data["country"], "AE")
        self.assertIn("postal", validate_delivery({**UAE, "address": {**UAE["address"], "postal": "00000"}})[1])
        self.assertIn("country", validate_delivery({"route": "international", "address": {
            **ABROAD, "country": "FR", "postal": "75001"}})[1])
        self.assertIn("postal", validate_delivery({"route": "international", "address": {
            **ABROAD, "country": "US", "postal": "00000", "state": "US-CA"}})[1])

    def test_forged_fields(self):
        for key, value in [("phone", "123"), ("city", ""), ("emirate", "AE-XX"), ("street", []),
                           ("unit", "x"*70), ("building", "a\x00b"), ("name", "\ud801")]:
            self.assertIn(key, validate_delivery({**UAE, "address": {**UAE["address"], key: value}})[1])
        for payload in ([], {"route": []}, {"route": "uae", "address": "old free text"}):
            with self.assertRaises(DesignError):
                parse_delivery(payload)

    def test_address_ownership_and_immutable_order_snapshot(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        app = Flask(__name__)
        app.secret_key = "isolated-test"
        app.testing = True
        path = os.path.join(directory, "db")
        store.initialize(path)
        app.teardown_appcontext(store.close_db)

        def db():
            return store.database(path)

        @app.before_request
        def account():
            if "owner" in session:
                g.account = {"id": session["owner"]}

        init_addresses(app, db)
        with app.app_context():
            for owner in ("one", "two"):
                db().execute("INSERT INTO accounts(id,email,password_hash,locale,created) VALUES(?,?,?,'en',1)",
                             (owner, owner+"@example.test", "unused"))
        client = app.test_client()
        url = "/api/addresses"
        self.assertEqual(client.get(url).status_code, 401)
        with client.session_transaction() as state:
            state.update(owner="one", role="buyer")
        first = client.post(url, json={**UAE, "action":"create"}).json
        key = first["selected"]
        self.assertTrue(first["entries"][0]["preferred"])
        snapshot = parse_delivery(first["entries"][0])[1]
        second = client.post(url, json={**UAE, "action":"create"}).json["selected"]
        changed = client.post(url, json={"id": second, "action":"default"}).json
        self.assertEqual([e["preferred"] for e in changed["entries"]], [True, False])
        self.assertEqual(changed["entries"][0]["id"], second)
        updated = client.post(url, json={"action":"update", "id":key, **UAE,
                                       "address":{**UAE["address"], "city":"Liwa"}}).json
        self.assertIn("Liwa", parse_delivery(updated["entries"][1])[1])
        self.assertIn("Al Ain", snapshot)
        with client.session_transaction() as state:
            state["owner"] = "two"
        self.assertEqual(client.get(url).json["entries"], [])
        for action in ("default", "delete", "update"):
            self.assertEqual(client.post(url, json={**UAE, "action":action, "id":key}).status_code, 404)
        with client.session_transaction() as state:
            state.update(owner="one", role="maker")
        self.assertEqual(client.get(url).status_code, 403)
        with client.session_transaction() as state:
            state["role"] = "buyer"
        self.assertEqual(len(client.post(url, json={"action":"delete", "id":key}).json["entries"]), 1)
        with app.app_context():
            db().execute("UPDATE accounts SET email='deleted-one@invalid.local' WHERE id='one'")
        self.assertEqual(client.get(url).json["entries"], [])
