import hmac
import io
import json
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import qrcode
from qrcode.image.svg import SvgPathImage
from flask import (Flask, abort, flash, jsonify, redirect, render_template,
                   request, send_file, session, url_for)
from werkzeug.exceptions import HTTPException

import store as s
from design import (COLORS, DEFAULT_PRODUCT, MOTIFS, POLICY, PRODUCTS, ROUTES,
                    DesignError, encode, product_for, starter, studio_products,
                    validate, worksheet)

app = Flask(__name__)
public_origin = os.environ.get("SADU_PUBLIC_ORIGIN", "").rstrip("/")
if public_origin:
    parsed_origin = urlsplit(public_origin)
    if (parsed_origin.scheme != "https" or not parsed_origin.netloc
            or parsed_origin.username or parsed_origin.password or parsed_origin.path
            or parsed_origin.query or parsed_origin.fragment):
        raise RuntimeError("SADU_PUBLIC_ORIGIN must be a bare HTTPS origin, such as https://studio.example")
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=bool(public_origin),
                  MAX_CONTENT_LENGTH=32 * 1024)
data_dir = Path(os.environ.get("SADU_DATA_DIR", Path(__file__).parent / "data"))
data_dir.mkdir(parents=True, exist_ok=True)
secret_file = data_dir / ".session-key"
try:
    with secret_file.open("x") as handle:
        handle.write(secrets.token_hex(32))
    secret_file.chmod(0o600)
except FileExistsError:
    pass
app.secret_key = os.environ.get("SADU_SECRET_KEY") or secret_file.read_text()
db_path = data_dir / "sadu.sqlite"
s.initialize(db_path)
app.teardown_appcontext(s.close_db)

STATES = {
    "review": ("In review", "قيد المراجعة"), "changes": ("Changes requested", "تعديلات مطلوبة"),
    "eligible": ("Ready for allocation", "جاهز للتوزيع"), "offer_open": ("Maker offer open", "العرض لدى الحرفية"),
    "waitlisted": ("Waitlisted", "قائمة الانتظار"), "offer_accepted": ("Maker confirmed", "وافقت الحرفية"),
    "quote_issued": ("Quote ready", "عرض السعر جاهز"), "ready": ("Ready to weave", "جاهز للنسج"),
    "weaving": ("Weaving", "قيد النسج"), "quality": ("Quality review", "مراجعة الجودة"),
    "dispatch_ready": ("Ready to dispatch", "جاهز للتسليم"), "dispatched": ("Dispatched / pickup", "تم الإرسال أو جاهز للاستلام"),
    "delivered": ("Delivered", "تم التسليم"), "canceled": ("Canceled", "ملغى"),
}


def db():
    return s.database(db_path)


def tr(en, ar):
    return ar if session.get("locale") == "ar" else en


def state_name(state):
    return tr(*STATES.get(state, (state, state)))


def aed(fils):
    if fils is None:
        return tr("To be quoted", "يحدد لاحقاً")
    amount = f"{fils / 100:,.2f}".removesuffix(".00")
    return tr(f"AED {amount}", f"{amount} د.إ")


def date(stamp):
    if not stamp:
        return ""
    uae = timezone(timedelta(hours=4))
    return datetime.fromtimestamp(stamp, tz=uae).strftime("%d %b %Y, %H:%M GST")


@app.context_processor
def template_context():
    return {"tr": tr, "lang": session.get("locale", "en"), "role": session.get("role", "buyer"),
            "csrf": session.get("csrf"), "state_name": state_name, "aed": aed,
            "date": date, "products": PRODUCTS, "colors": COLORS, "motifs": MOTIFS,
            "routes": ROUTES, "policy": POLICY}


def require(*roles):
    if session.get("role", "buyer") not in roles:
        abort(403)


@app.before_request
def session_and_expiry():
    if request.endpoint in {"static", "health", "verify", "qr"}:
        return
    session.setdefault("buyer", s.uid())
    session.setdefault("csrf", secrets.token_urlsafe(24))
    if request.method == "POST":
        token = request.headers.get("X-CSRF-Token") or request.form.get("csrf", "")
        if not hmac.compare_digest(token.encode(), session["csrf"].encode()):
            abort(403)
    with s.write(db()):
        s.ensure_workspace(db(), session["buyer"])
    if request.endpoint in {"orders", "seller", "operator", "order", "command", "work_order"}:
        with s.write(db()):
            s.expire(db(), session["buyer"])


@app.after_request
def headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; "
        "script-src 'self'; base-uri 'none'; frame-ancestors 'self'; form-action 'self'"
    )
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.errorhandler(HTTPException)
def http_error(error):
    from locales import translate_error, translate_http_title

    locale = session.get("locale", "en")
    message = translate_error(error.description, locale, error.code)
    if request.path.startswith("/api/"):
        return jsonify(error=message), error.code
    title = translate_http_title(error.name, locale, error.code)
    return render_template("error.html", title=title, message=message), error.code


@app.errorhandler(DesignError)
def design_error(error):
    from locales import translate_error

    message = translate_error(error, session.get("locale", "en"), 422)
    if request.path.startswith("/api/"):
        return jsonify(error=message), 422
    title = "تحقق من التفاصيل" if session.get("locale") == "ar" else "Check the details"
    return render_template("error.html", title=title, message=message), 422


@app.get("/health")
def health():
    db().execute("SELECT version FROM rules LIMIT 1").fetchone()
    return {"status": "ok", "release": os.environ.get("SADU_RELEASE", "unknown")}


@app.post("/view/<view>")
def change_view(view):
    if view not in {"buyer", "maker", "operator"}:
        abort(404)
    session["role"] = view
    if view == "maker":
        maker = request.form.get("maker", session.get("maker", "b"))
        if maker not in {"a", "b", "c"}:
            abort(400)
        session["maker"] = maker
    return redirect(url_for({"buyer": "studio", "maker": "seller", "operator": "operator"}[view]))


@app.post("/language")
def language():
    session["locale"] = "ar" if session.get("locale") != "ar" else "en"
    back = request.form.get("back", "/")
    return redirect(back if back.startswith("/") and not back.startswith("//") and "\\" not in back else "/")


def scoped_order(order_id):
    order = s.order_row(db(), order_id)
    if not order:
        abort(404)
    role = session.get("role", "buyer")
    if role == "buyer" and order["buyer"] == session["buyer"]:
        return order
    if role == "operator" and order["buyer"] == session["buyer"]:
        return order
    if role == "maker":
        offer = s.live_offer(db(), order_id)
        if (order["buyer"] == session["buyer"] and offer
                and offer["maker"] == session.get("maker")):
            return order
    abort(404)


def design_view(row, order_id=None, exact=False, route="pickup", product_key=DEFAULT_PRODUCT, copy=False):
    rules = s.workspace_rules_for(db(), session["buyer"])
    recipe = json.loads(row["recipe"]) if row else starter(rules, product_key)
    recipe.setdefault("product", DEFAULT_PRODUCT)
    recipe["locale"] = session.get("locale", "en")
    owned = row if not copy else None
    return render_template("studio.html", page="studio", product=product_for(recipe), boot={
        "recipe": recipe, "starters": {key: starter(rules, key) for key in PRODUCTS}, "rules": rules, "colors": COLORS,
        "motifs": MOTIFS, "products": studio_products(), "design": owned["id"] if owned else None,
        "version": owned["version"] if owned else None, "resume": owned["resume"] if owned else None,
        "order": order_id, "loaded": bool(row), "exact": exact, "route": route,
        "locale": recipe["locale"], "csrf": session["csrf"], "studioUrl": url_for("studio"),
    })


@app.get("/")
def story():
    editor = {key: request.args[key] for key in ("design", "order", "product") if request.args.get(key)}
    if editor:
        return redirect(url_for("studio", **editor))
    return render_template("story.html", page="story")


@app.get("/studio")
def studio():
    order_id = request.args.get("order")
    design_id = request.args.get("design")
    if not order_id and not design_id:
        session["role"] = "buyer"
    require("buyer")
    if order_id:
        order = scoped_order(order_id)
        if order["state"] != "changes":
            abort(409, "This commission is not waiting for design changes.")
        return design_view(s.revision(db(), order["design"]), order_id, route=order["route"])
    if design_id:
        row = s.revision(db(), design_id)
        if not row or row["buyer"] != session["buyer"]:
            abort(404)
        return design_view(row)
    product_key = request.args.get("product", DEFAULT_PRODUCT)
    if product_key not in PRODUCTS:
        abort(404)
    return design_view(None, product_key=product_key)


@app.get("/resume/<token>")
def resume(token):
    source = db().execute("SELECT * FROM designs WHERE resume = ?", (token,)).fetchone()
    source_version = request.args.get("r", type=int)
    if not source:
        abort(404)
    row = s.revision(db(), source["id"], source_version)
    if not row:
        abort(404)
    session["role"] = "buyer"
    if source["buyer"] == session["buyer"]:
        return design_view(row, exact=True)
    # Opening a share link loads the saved revision into an independent draft.
    return design_view(row, exact=True, copy=True)


@app.get("/api/catalogue")
def catalogue():
    public_products = studio_products()
    return {"product": public_products[DEFAULT_PRODUCT], "products": public_products,
            "motifs": MOTIFS, "colors": COLORS, "rules": s.workspace_rules_for(db(), session["buyer"])}


def save_design(payload):
    recipe = validate(payload.get("recipe"), s.workspace_rules_for(db(), session["buyer"]))
    design_id = payload.get("design")
    if design_id is not None and not isinstance(design_id, str):
        abort(400)
    raw = encode(recipe)
    if design_id:
        row = s.revision(db(), design_id)
        if not row or row["buyer"] != session["buyer"]:
            abort(404)
        if row["recipe"] == raw:
            return row
        if payload.get("version") != row["version"]:
            abort(409, "A newer design revision exists. Reopen the saved design to continue.")
        version = row["version"] + 1
    else:
        design_id = s.uid()
        version = 1
        db().execute("INSERT INTO designs VALUES (?, ?, ?)",
                     (design_id, session["buyer"], secrets.token_urlsafe(24)))
    db().execute("INSERT INTO revisions VALUES (?, ?, ?)", (design_id, version, raw))
    return s.revision(db(), design_id)


def body():
    payload = request.get_json()
    if not isinstance(payload, dict):
        abort(400)
    return payload


@app.post("/api/designs")
def save():
    require("buyer")
    with s.write(db()):
        row = save_design(body())
    return {"design": row["id"], "version": row["version"],
            "resume": url_for("resume", token=row["resume"], r=row["version"])}


@app.post("/api/quote-requests")
def request_quote():
    require("buyer")
    payload = body()
    route = payload.get("route")
    if not isinstance(route, str) or route not in ROUTES:
        raise DesignError("Choose a fulfilment route.")
    submission_key = payload.get("submission_key")
    if submission_key is not None and (not isinstance(submission_key, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{16,100}", submission_key)):
        abort(400, "Use a valid commission submission key.")
    with s.write(db()):
        if submission_key and not payload.get("order"):
            existing = db().execute("SELECT id FROM orders WHERE buyer = ? AND submission_key = ?",
                                    (session["buyer"], submission_key)).fetchone()
            if existing:
                return {"url": url_for("order", order_id=existing["id"])}
        row = save_design(payload)
        order_id = payload.get("order")
        if order_id:
            if not isinstance(order_id, str):
                abort(400)
            existing = scoped_order(order_id)
            if existing["state"] != "changes" or existing["design"] != row["id"]:
                abort(409, "The commission is not awaiting this revision.")
            db().execute("""UPDATE orders SET revision = ?, route = ?, cycle = cycle + 1,
                            review_note = NULL, attribution = 0 WHERE id = ?""",
                         (row["version"], route, order_id))
            s.change(db(), order_id, "review", "buyer", "A design was resubmitted for review.")
        else:
            order_id = s.uid()
            db().execute("""INSERT INTO orders
                (id, buyer, design, revision, route, state, created, submission_key)
                VALUES (?, ?, ?, ?, ?, 'review', ?, ?)""",
                         (order_id, session["buyer"], row["id"], row["version"], route,
                          s.now(), submission_key))
            s.change(db(), order_id, "review", "buyer", "Design and fulfilment route submitted.")
    return {"url": url_for("order", order_id=order_id)}


@app.get("/orders")
def orders():
    require("buyer")
    rows = db().execute("SELECT * FROM orders WHERE buyer = ? ORDER BY created DESC",
                        (session["buyer"],)).fetchall()
    return render_template("dashboard.html", page="orders", rows=with_products(rows))


def with_products(rows):
    return [{**row, "product": product_for(json.loads(s.revision(db(), row["design"], row["revision"])["recipe"]))}
            for row in rows]


@app.get("/maker")
def seller():
    require("maker")
    maker_id = session["maker"]
    maker = db().execute("SELECT * FROM workspace_makers WHERE workspace = ? AND id = ?",
                         (session["buyer"], maker_id)).fetchone()
    rows = db().execute("""SELECT orders.*, offers.payout, offers.hours, offers.expires,
        offers.state AS offer_state FROM orders
        JOIN offers ON offers.order_id = orders.id
        WHERE offers.maker = ? AND offers.state IN ('open', 'accepted', 'complete')
          AND orders.buyer = ? ORDER BY orders.created DESC""", (maker_id, session["buyer"])).fetchall()
    makers = db().execute("SELECT * FROM workspace_makers WHERE workspace = ? ORDER BY id",
                          (session["buyer"],)).fetchall()
    return render_template("dashboard.html", page="maker", rows=with_products(rows), maker=maker, makers=makers,
                           used=s.usage(db(), maker, s.now(), session["buyer"]))


@app.post("/maker/capacity")
def capacity():
    require("maker")
    try:
        hours = int(request.form["capacity"])
        if not 0 <= hours <= 160:
            raise ValueError
    except (KeyError, ValueError):
        raise DesignError("Enter a capacity between 0 and 160 hours.")
    with s.write(db()):
        maker = db().execute("SELECT * FROM workspace_makers WHERE workspace = ? AND id = ?",
                             (session["buyer"], session["maker"])).fetchone()
        used = s.usage(db(), maker, s.now(), session["buyer"])
        if hours < used and hours < maker["capacity"]:
            raise DesignError("Keep capacity at or above committed hours, or pause new offers.")
        db().execute("UPDATE workspace_makers SET capacity = ?, paused = ? WHERE workspace = ? AND id = ?",
                     (hours, int("paused" in request.form), session["buyer"], session["maker"]))
    flash(tr("Capacity updated.", "تم تحديث السعة."))
    return redirect(url_for("seller"))


def quote_components(product, item, maker_payout):
    # These shares model the demo rate card and do not represent local prices.
    materials = (product["item"] * 18 + 50) // 100
    packaging = (product["item"] * 5 + 50) // 100
    coordination_fee = item - maker_payout - materials - packaging
    return {"maker_payout": maker_payout, "materials": materials,
            "packaging": packaging, "coordination_fee": coordination_fee}


@app.get("/operator")
def operator():
    require("operator")
    workspace = session["buyer"]
    rows = db().execute("SELECT * FROM orders WHERE buyer = ? ORDER BY created DESC", (workspace,)).fetchall()
    makers = db().execute("SELECT * FROM workspace_makers WHERE workspace = ? ORDER BY id", (workspace,)).fetchall()
    example = PRODUCTS["bookmark"]
    return render_template("dashboard.html", page="operator", rows=with_products(rows),
                           rules=s.workspace_rules_for(db(), workspace),
                           scenario_components=quote_components(example, example["item"], example["payout"]),
                           loads=[(maker, s.usage(db(), maker, s.now(), workspace)) for maker in makers])


@app.post("/operator/rules")
def update_rules():
    require("operator")
    try:
        limits = {key: int(request.form[key]) for key in ("max_bands", "max_repeat", "max_colors")}
    except (KeyError, ValueError):
        raise DesignError("Enter valid studio limits.")
    if not (1 <= limits["max_bands"] <= 8 and 1 <= limits["max_repeat"] <= 8
            and 2 <= limits["max_colors"] <= 4):
        raise DesignError("Bands and repeats must be 1–8, and yarns 2–4.")
    available = [key for key in MOTIFS if key in request.form.getlist("motif")]
    if not available:
        raise DesignError("Keep at least one motif available.")
    with s.write(db()):
        workspace = session["buyer"]
        current = s.workspace_rules_for(db(), workspace)
        new_rules = {**limits, "motifs": available, "allow_text": "allow_text" in request.form,
                     "version": current["version"] + 1}
        db().execute("INSERT INTO workspace_rules VALUES (?, ?, ?)",
                     (workspace, new_rules["version"], encode(new_rules)))
    flash(tr("Published a new studio rules version.", "تم نشر إصدار جديد لقواعد الاستوديو."))
    return redirect(url_for("operator"))


@app.get("/orders/<order_id>")
def order(order_id):
    row = scoped_order(order_id)
    recipe = json.loads(s.revision(db(), row["design"], row["revision"])["recipe"])
    product = product_for(recipe)
    events = db().execute("SELECT * FROM events WHERE order_id = ? ORDER BY id DESC", (order_id,)).fetchall()
    if session.get("role", "buyer") == "buyer":
        # Public progress is a small customer journey, not the operational audit
        # stream. Collapse allocation changes and remove internal notes/actors.
        public_states = {
            "eligible": "review", "offer_open": "review", "waitlisted": "review",
            "offer_accepted": "review",
        }
        projected = []
        for event in events:
            state = public_states.get(event["state"], event["state"])
            if projected and projected[-1]["state"] == state:
                continue
            projected.append({"id": event["id"], "at": event["at"], "state": state,
                              "actor": "customer", "note": None})
        events = projected
    offer = s.live_offer(db(), order_id)
    quote = s.latest_quote(db(), order_id)
    record = db().execute("SELECT * FROM records WHERE order_id = ?", (order_id,)).fetchone()
    return render_template("order.html", row=row, events=events, offer=offer, quote=quote,
                           record=record, recipe=recipe, product=product, item=product["item"],
                           delivery=s.draft_delivery(row))


def money(field):
    try:
        amount = int(request.form[field])
        if not 0 <= amount <= 100000:
            raise ValueError
        return amount * 100
    except (KeyError, ValueError):
        raise DesignError("Enter a whole AED amount between 0 and 100,000.")


def note(required=False):
    value = request.form.get("note", "").strip()
    if (required and not value) or len(value) > 300:
        raise DesignError("Enter a short reason of up to 300 characters.")
    return value


def expect(state, *allowed):
    if state not in allowed:
        abort(409, "This action is unavailable at the current commission stage. Refresh to see its status.")


def review_action(row, action):
    order_id, state = row["id"], row["state"]
    if action == "review":
        expect(state, "review")
        recipe = json.loads(s.revision(db(), row["design"], row["revision"])["recipe"])
        validate(recipe, s.workspace_rules_for(db(), row["buyer"]))
        if recipe["inscription"] and request.form.get("proof") != "yes":
            raise DesignError("Confirm that the woven inscription proof was reviewed.")
        db().execute("UPDATE orders SET review_note = NULL WHERE id = ?", (order_id,))
        s.change(db(), order_id, "eligible", "operator", note() or "Design reviewed for the demo.")
        s.allocate(db(), order_id)
    elif action == "changes":
        expect(state, "review", "offer_accepted", "quote_issued", "offer_open", "waitlisted")
        reason = note(required=True)
        db().execute("UPDATE offers SET state = 'released' WHERE order_id = ? AND state IN ('accepted', 'open')",
                     (order_id,))
        db().execute("UPDATE orders SET review_note = ? WHERE id = ?", (reason, order_id))
        s.change(db(), order_id, "changes", "operator", reason)
    elif action == "retry":
        expect(state, "waitlisted")
        db().execute("UPDATE orders SET cycle = cycle + 1 WHERE id = ?", (order_id,))
        s.allocate(db(), order_id)


def maker_action(row, action):
    order_id, state = row["id"], row["state"]
    offer = s.live_offer(db(), order_id)
    if action in {"accept", "decline", "maker_changes"}:
        expect(state, "offer_open")
        if request.form.get("offer") != offer["id"] or offer["expires"] <= s.now():
            abort(409, "The offer changed or expired.")
        if action == "maker_changes":
            reason = note(required=True)
            db().execute("UPDATE offers SET state = 'released' WHERE id = ?", (offer["id"],))
            db().execute("UPDATE orders SET review_note = ? WHERE id = ?", (reason, order_id))
            s.change(db(), order_id, "changes", "maker", reason)
            return
        db().execute("UPDATE offers SET state = ? WHERE id = ?",
                     ("accepted" if action == "accept" else "declined", offer["id"]))
        if action == "accept":
            s.change(db(), order_id, "offer_accepted", "maker", "The demo maker confirmed availability.")
        else:
            s.change(db(), order_id, "eligible", "maker", "The offer was declined and capacity released.")
            s.allocate(db(), order_id)
    elif action == "start":
        expect(state, "ready")
        s.change(db(), order_id, "weaving", "maker")
    elif action == "finish":
        expect(state, "weaving")
        db().execute("UPDATE orders SET attribution = ? WHERE id = ?",
                     (int(request.form.get("attribution") == "yes"), order_id))
        s.change(db(), order_id, "quality", "maker", "Submitted for demo quality review.")


def fulfilment_action(row, action):
    order_id, state = row["id"], row["state"]
    if action == "quality_pass":
        expect(state, "quality")
        if request.form.get("inspection") != "yes":
            raise DesignError("Confirm the demo inspection before issuing provenance.")
        db().execute("INSERT INTO records (token, order_id, issued) VALUES (?, ?, ?)",
                     (secrets.token_urlsafe(22), order_id, s.now()))
        s.change(db(), order_id, "dispatch_ready", "operator", "Demo inspection passed and provenance issued.")
    elif action == "rework":
        expect(state, "quality")
        s.change(db(), order_id, "weaving", "operator", note(required=True))
    elif action == "dispatch":
        expect(state, "dispatch_ready")
        s.change(db(), order_id, "dispatched", "operator", "Demo dispatch or pickup recorded.")
    elif action == "deliver":
        expect(state, "dispatched")
        db().execute("UPDATE offers SET state = 'complete' WHERE order_id = ? AND state = 'accepted'", (order_id,))
        s.change(db(), order_id, "delivered", "operator", "Demo delivery recorded.")
    elif action == "revoke":
        record = db().execute("SELECT * FROM records WHERE order_id = ?", (order_id,)).fetchone()
        if not record or record["revoked"]:
            abort(409)
        db().execute("UPDATE records SET revoked = ? WHERE order_id = ?", (s.now(), order_id))
        s.change(db(), order_id, state, "operator", "Demo provenance revoked.")


@app.post("/orders/<order_id>/<action>")
def command(order_id, action):
    operator_actions = {"review", "changes", "retry", "quote", "quality_pass", "rework",
                        "dispatch", "deliver", "revoke"}
    maker_actions = {"accept", "decline", "maker_changes", "start", "finish"}
    if action in operator_actions:
        require("operator")
    elif action in maker_actions:
        require("maker")
    elif action == "assent":
        require("buyer")
    elif action == "cancel":
        require("buyer", "operator")
    else:
        abort(404)
    with s.write(db()):
        row = scoped_order(order_id)
        state = row["state"]
        if action in {"review", "changes", "retry"}:
            review_action(row, action)
        elif action in maker_actions:
            maker_action(row, action)
        elif action == "quote":
            expect(state, "offer_accepted", "quote_issued")
            recipe = json.loads(s.revision(db(), row["design"], row["revision"])["recipe"])
            validate(recipe, s.workspace_rules_for(db(), row["buyer"]))
            product = product_for(recipe)
            item, delivery = money("item"), money("delivery")
            offer = s.live_offer(db(), order_id)
            components = quote_components(product, item, offer["payout"])
            if components["coordination_fee"] < 0:
                raise DesignError("The item price must cover the modeled maker payout, materials and packaging.")
            if row["route"] == "pickup" and delivery != 0:
                raise DesignError("Set delivery to zero for pickup.")
            s.issue_quote(db(), row, item, delivery, note(required=row["route"] == "international"), components)
        elif action == "assent":
            expect(state, "quote_issued")
            quote = s.latest_quote(db(), order_id)
            if (quote["id"] != request.form.get("quote") or quote["revision"] != row["revision"]
                    or quote["expires"] <= s.now() or request.form.get("assent") != "yes"):
                abort(409, "Confirm the current design, quote and demo terms.")
            recipe = json.loads(s.revision(db(), row["design"], row["revision"])["recipe"])
            validate(recipe, s.workspace_rules_for(db(), row["buyer"]))
            db().execute("UPDATE orders SET accepted_quote = ? WHERE id = ?", (quote["id"], order_id))
            s.change(db(), order_id, "ready", "buyer",
                     f"Design r{row['revision']}, quote v{quote['version']} and terms {quote['policy']} accepted. No charge.")
        elif action == "cancel":
            expect(state, "review", "changes", "waitlisted", "offer_open", "offer_accepted", "quote_issued", "ready")
            db().execute("UPDATE offers SET state = 'released' WHERE order_id = ? AND state IN ('open', 'accepted')",
                         (order_id,))
            s.change(db(), order_id, "canceled", session.get("role", "buyer"))
        else:
            fulfilment_action(row, action)
    if action in {"decline", "maker_changes"}:
        return redirect(url_for("seller"))
    return redirect(url_for("order", order_id=order_id))


@app.get("/orders/<order_id>/work-sheet")
def work_order(order_id):
    require("maker", "operator")
    row = scoped_order(order_id)
    if not row["accepted_quote"]:
        abort(404)
    recipe = json.loads(s.revision(db(), row["design"], row["revision"])["recipe"])
    return render_template("worksheet.html", row=row, recipe=recipe, product=product_for(recipe),
                           bands=worksheet(recipe))


def public_record(token):
    record = db().execute("""SELECT records.issued, records.revoked, orders.attribution,
        orders.revision, makers.name, revisions.recipe FROM records JOIN orders ON orders.id = records.order_id
        JOIN revisions ON revisions.design = orders.design AND revisions.version = orders.revision
        JOIN offers ON offers.order_id = orders.id AND offers.state IN ('accepted', 'complete')
        JOIN makers ON makers.id = offers.maker WHERE token = ?""", (token,)).fetchone()
    if not record:
        abort(404)
    public = dict(record)
    recipe = json.loads(public["recipe"])
    recipe["inscription"] = ""
    public["recipe"] = encode(recipe)
    return public


@app.get("/verify/<token>")
def verify(token):
    locale = request.args.get("locale")
    if locale in {"en", "ar"}:
        session["locale"] = locale
    record = public_record(token)
    public_recipe = json.loads(record["recipe"])
    return render_template("verify.html", public=True, record=record,
                           product=product_for(public_recipe), recipe=public_recipe)


@app.get("/verify/<token>/qr")
def qr(token):
    public_record(token)
    buf = io.BytesIO()
    origin = public_origin
    path = url_for("verify", token=token, _external=not origin)
    image = qrcode.make(f"{origin}{path}", image_factory=SvgPathImage)
    image.save(buf)
    buf.seek(0)
    return send_file(buf, mimetype="image/svg+xml")
