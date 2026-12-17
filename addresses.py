"""Structured destinations and private buyer address books."""
import json
import os
import re
from pathlib import Path

import phonenumbers as phone
from flask import Blueprint, abort, g, request, session

import store
from design import DesignError

# ISO 3166-1 alpha-2, Debian iso-codes 4.18.0, iso_3166-1.json.
# Only identifiers are stored. Browser CLDR supplies localized country names.
COUNTRIES = """
AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS
BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE
EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM
HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC
LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA
NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW
SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO
TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW
""".split()
PHONE_CODES = {k: phone.country_code_for_region(k) for k in sorted(phone.SUPPORTED_REGIONS)}

# Postal rules and subdivision names adapted from google-i18n-address 3.1.1.
RULES = json.loads(Path(__file__).with_name("address-rules.json").read_text())
EMIRATES = {
    "AE-AZ": ("Abu Dhabi", "أبوظبي"), "AE-DU": ("Dubai", "دبي"),
    "AE-SH": ("Sharjah", "الشارقة"), "AE-AJ": ("Ajman", "عجمان"),
    "AE-UQ": ("Umm Al Quwain", "أم القيوين"), "AE-RK": ("Ras Al Khaimah", "رأس الخيمة"),
    "AE-FU": ("Fujairah", "الفجيرة"),
}
LIMITS = dict(name=100, phone=40, phone_country=2, city=100, instructions=200,
              area=100, street=120, building=100, unit=60, landmark=120, emirate=5,
              country=2, organization=100, line1=140, line2=140, state=6, postal=16)


def destinations():
    enabled = os.environ.get("SADU_SHIPPING_COUNTRIES", "GB,US,CA,SA")
    return {c: RULES[c] for code in enabled.split(",") if (c := code.strip().upper()) in RULES}


def normalize_phone(value, region):
    try:
        if region not in phone.SUPPORTED_REGIONS or not re.fullmatch(r"[+\d\s().-]+", value):
            return None
        number = phone.parse(value, region)
        if not phone.is_valid_number(number):
            return None
        return phone.format_number(number, phone.PhoneNumberFormat.E164)
    except phone.NumberParseException:
        return None


def validate_delivery(payload):
    route = payload.get("route") if isinstance(payload, dict) else None
    if route == "pickup":
        return {}, {}
    if route not in ("uae", "international"):
        return {}, {"route": "route"}
    raw = payload.get("address")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (TypeError, ValueError, RecursionError):
            raw = None
    if not isinstance(raw, dict):
        return {}, {"name": "required"}
    fields = ["name", "phone", "phone_country", "city", "instructions"]
    required = {"name", "city", "phone", "phone_country"}
    if route == "uae":
        fields += ["emirate", "area", "street", "building", "unit", "landmark"]
        required.update(("emirate", "area", "street", "building"))
    else:
        fields += ["country", "organization", "line1", "line2", "state", "postal"]
        required.update(("country", "line1"))
    errors, data = {}, {}
    for key in fields:
        val = raw.get(key, "")
        if (not isinstance(val, str) or len(val) > LIMITS[key]
                or re.search(r"[\x00-\x08\x0b-\x1f\x7f\ud800-\udfff\u202a-\u202e]", val)):
            errors[key] = "invalid"
            val = ""
        data[key] = " ".join(val.split())
    if route == "uae":
        if data["emirate"] not in EMIRATES:
            errors["emirate"] = "invalid"
        if raw.get("postal") not in (None, ""):
            errors["postal"] = "invalid"
        data["country"] = "AE"
    else:
        rule = destinations().get(data["country"])
        if not rule:
            errors["country"] = "country"
        else:
            if rule["states"] and data["state"] not in rule["states"]:
                errors["state"] = "invalid"
            if not rule["states"]:
                data["state"] = ""
            data["postal"] = data["postal"].upper()
            if "Z" in rule["required"]:
                required.add("postal")
            if data["postal"] and (data["postal"].startswith("00000") or
                                   not re.fullmatch(rule["postal"], data["postal"], re.ASCII)):
                errors["postal"] = "postal"
    normalized = normalize_phone(data["phone"], data["phone_country"])
    if not normalized:
        errors["phone"] = "phone"
    else:
        data["phone"] = normalized
        # A full +number overrides the default national dialling region.
        phone_region = phone.region_code_for_number(phone.parse(normalized))
        if phone_region in PHONE_CODES:
            data["phone_country"] = phone_region
    for key in fields:
        if key in required and not data[key]:
            errors[key] = "required"
    return data, errors


def parse_delivery(payload):
    data, errors = validate_delivery(payload)
    if errors:
        raise DesignError("Check the delivery details and contact number.")
    if not data:
        return "pickup", "", None
    country = data["country"]
    lines = [data["name"], data["phone"]]
    if country == "AE":
        lines += [data["unit"], data["building"], data["street"], data["area"], data["city"],
                  EMIRATES[data["emirate"]][0], "AE", data["landmark"]]
        region = None
    else:
        lines += [data["organization"], data["line1"], data["line2"]]
        if country == "GB":
            lines.extend([data["city"], data["postal"]])
        else:
            city = data["city"] + ("," if country == "US" else "")
            lines.append(" ".join(filter(None, [city, data["state"][3:], data["postal"]])))
        lines.append(country)
        region = "gulf" if country == "SA" else "world"
    if data["instructions"]:
        lines.append("Instructions: " + data["instructions"])
    return payload["route"], "\n".join(filter(None, lines)), region


def init_addresses(app, db):
    with app.app_context():
        db().executescript("""
        CREATE TABLE IF NOT EXISTS saved_addresses (
            id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            route TEXT NOT NULL, details TEXT NOT NULL, preferred INTEGER NOT NULL DEFAULT 0
        );
        CREATE UNIQUE INDEX IF NOT EXISTS one_default_address
            ON saved_addresses(owner) WHERE preferred=1;
        CREATE TRIGGER IF NOT EXISTS clear_address_book AFTER UPDATE OF email ON accounts
            WHEN NEW.email = 'deleted-' || NEW.id || '@invalid.local'
            BEGIN DELETE FROM saved_addresses WHERE owner=NEW.id; END;
        """)

    bp = Blueprint("addresses", __name__, url_prefix="/api/addresses")

    @app.context_processor
    def address_context():
        return {"address_rules": destinations(), "emirates": EMIRATES, "address_limits": LIMITS,
                "phone_codes": PHONE_CODES, "countries": COUNTRIES}

    @bp.post("/validate")
    def validate():
        data, errors = validate_delivery(request.get_json())
        return {"errors": errors, "phone": data.get("phone") if not errors else None}, 400 if errors else 200

    @bp.post("/phone")
    def check_phone():
        data = request.get_json()
        if not isinstance(data, dict) or not all(isinstance(data.get(k), str) for k in ("phone", "phone_country")):
            abort(400)
        region = data["phone_country"]
        number = normalize_phone(data["phone"][:41], region) if len(data["phone"]) <= 40 else None
        if not number:
            return {"errors": {"phone": "phone"}}, 400
        parsed = phone.parse(number)
        fmt = phone.PhoneNumberFormat
        style = fmt.NATIONAL if phone.region_code_for_number(parsed) == region else fmt.INTERNATIONAL
        return {"display": phone.format_number(parsed, style)}

    @bp.route("", methods=["GET", "POST"])
    def book():
        if not g.get("account"):
            abort(401)
        if session.get("role") != "buyer":
            abort(403)
        owner = g.account["id"]
        connection = db()
        if request.method == "POST":
            data = request.get_json()
            if not isinstance(data, dict):
                abort(400)
            key, action = data.get("id"), data.get("action")
            with store.write(connection):
                if action != "create":
                    if not isinstance(key, str) or not connection.execute(
                        "SELECT 1 FROM saved_addresses WHERE id=? AND owner=?", (key, owner)
                    ).fetchone():
                        abort(404)
                if action in ("create", "update"):
                    address, errors = validate_delivery(data)
                    if errors or not address:
                        return {"errors": errors or {"route": "route"}}, 400
                    values = (data["route"], json.dumps(address))
                    if action == "create":
                        count = connection.execute("SELECT count(*) FROM saved_addresses WHERE owner=?", (owner,)).fetchone()[0]
                        if count >= 25:
                            return {"errors": {"route": "limit"}}, 400
                        key = store.uid()
                        connection.execute("INSERT INTO saved_addresses VALUES(?,?,?,?,?)",
                                           (key, owner, *values, int(count == 0)))
                    else:
                        connection.execute("UPDATE saved_addresses SET route=?,details=? WHERE id=? AND owner=?",
                                           (*values, key, owner))
                elif action == "delete":
                    connection.execute("DELETE FROM saved_addresses WHERE id=? AND owner=?", (key, owner))
                elif action == "default":
                    connection.execute("UPDATE saved_addresses SET preferred=0 WHERE owner=?", (owner,))
                    connection.execute("UPDATE saved_addresses SET preferred=1 WHERE id=? AND owner=?", (key, owner))
                else:
                    abort(400)
        rows = connection.execute("SELECT * FROM saved_addresses WHERE owner=? ORDER BY preferred DESC,rowid", (owner,))
        return {"entries": [dict(id=r["id"], address=json.loads(r["details"]), route=r["route"],
                                 preferred=bool(r["preferred"])) for r in rows],
                "selected": key if request.method == "POST" else None}

    app.register_blueprint(bp)
