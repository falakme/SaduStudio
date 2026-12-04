import hmac
import io
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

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
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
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
    if request.endpoint in {"static", "health", "catalogue", "verify", "qr"}:
        return
    session.setdefault("buyer", s.uid())
    session.setdefault("csrf", secrets.token_urlsafe(24))
    if request.method == "POST":
        token = request.headers.get("X-CSRF-Token") or request.form.get("csrf", "")
        if not hmac.compare_digest(token.encode(), session["csrf"].encode()):
            abort(403)
    if request.endpoint in {"orders", "seller", "operator", "order", "command", "work_order"}:
        with s.write(db()):
            s.expire(db())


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
    if request.path.startswith("/api/"):
        return jsonify(error=error.description), error.code
    return render_template("error.html", title=error.name, message=error.description), error.code


@app.errorhandler(DesignError)
def design_error(error):
    if request.path.startswith("/api/"):
        return jsonify(error=str(error)), 422
    return render_template("error.html", title="Check the details", message=str(error)), 422


@app.get("/health")
def health():
    db().execute("SELECT version FROM rules LIMIT 1").fetchone()
    return {"status": "ok"}


@app.post("/view/<view>")
def change_view(view):
    if view not in {"buyer", "maker", "operator"}:
        abort(404)
    session["role"] = view
    if view == "maker":
        maker = request.form.get("maker", "b")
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
    if role == "operator":
        return order
    if role == "maker":
        offer = s.live_offer(db(), order_id)
        if offer and offer["maker"] == session.get("maker"):
            return order
    abort(404)


def design_view(row, order_id=None, exact=False, route="pickup", product_key=DEFAULT_PRODUCT, copy=False):
    rules = s.current_rules(db())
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
            "motifs": MOTIFS, "colors": COLORS, "rules": s.current_rules(db())}


def save_design(payload):
    recipe = validate(payload.get("recipe"), s.current_rules(db()))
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
    with s.write(db()):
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
            existing = db().execute("""SELECT id FROM orders WHERE buyer = ? AND design = ?
                AND revision = ? AND route = ? AND state != 'canceled'""",
                                    (session["buyer"], row["id"], row["version"], route)).fetchone()
            if existing:
                order_id = existing["id"]
            else:
                order_id = s.uid()
                db().execute("""INSERT INTO orders (id, buyer, design, revision, route, state, created)
                                VALUES (?, ?, ?, ?, ?, 'review', ?)""",
                             (order_id, session["buyer"], row["id"], row["version"], route, s.now()))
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
    maker = db().execute("SELECT * FROM makers WHERE id = ?", (maker_id,)).fetchone()
    rows = db().execute("""SELECT orders.*, offers.payout, offers.state AS offer_state FROM orders
        JOIN offers ON offers.order_id = orders.id
        WHERE offers.maker = ? AND offers.state IN ('open', 'accepted', 'complete')
        ORDER BY orders.created DESC""", (maker_id,)).fetchall()
    makers = db().execute("SELECT * FROM makers ORDER BY id").fetchall()
    return render_template("dashboard.html", page="maker", rows=with_products(rows), maker=maker, makers=makers,
                           used=s.usage(db(), maker, s.now()))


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
        maker = db().execute("SELECT * FROM makers WHERE id = ?", (session["maker"],)).fetchone()
        used = s.usage(db(), maker, s.now())
        if hours < used and hours < maker["capacity"]:
            raise DesignError("Keep capacity at or above committed hours, or pause new offers.")
        db().execute("UPDATE makers SET capacity = ?, paused = ? WHERE id = ?",
                     (hours, int("paused" in request.form), session["maker"]))
    flash(tr("Capacity updated.", "تم تحديث السعة."))
    return redirect(url_for("seller"))


@app.get("/operator")
def operator():
    require("operator")
    rows = db().execute("SELECT * FROM orders ORDER BY created DESC").fetchall()
    makers = db().execute("SELECT * FROM makers ORDER BY id").fetchall()
    return render_template("dashboard.html", page="operator", rows=with_products(rows), rules=s.current_rules(db()),
                           loads=[(maker, s.usage(db(), maker, s.now())) for maker in makers])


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
        current = s.current_rules(db())
        new_rules = {**limits, "motifs": available, "allow_text": "allow_text" in request.form,
                     "version": current["version"] + 1}
        db().execute("INSERT INTO rules VALUES (?, ?)", (new_rules["version"], encode(new_rules)))
    flash(tr("Published a new studio rules version.", "تم نشر إصدار جديد لقواعد الاستوديو."))
    return redirect(url_for("operator"))


@app.get("/orders/<order_id>")
def order(order_id):
    row = scoped_order(order_id)
    recipe = json.loads(s.revision(db(), row["design"], row["revision"])["recipe"])
    product = product_for(recipe)
    events = db().execute("SELECT * FROM events WHERE order_id = ? ORDER BY id DESC", (order_id,)).fetchall()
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
        validate(recipe, s.current_rules(db()))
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
            validate(recipe, s.current_rules(db()))
            item, delivery = money("item"), money("delivery")
            if item < s.live_offer(db(), order_id)["payout"]:
                raise DesignError("The item price must cover the agreed maker payout.")
            if row["route"] == "pickup" and delivery != 0:
                raise DesignError("Set delivery to zero for pickup.")
            s.issue_quote(db(), row, item, delivery, note(required=row["route"] == "international"))
        elif action == "assent":
            expect(state, "quote_issued")
            quote = s.latest_quote(db(), order_id)
            if (quote["id"] != request.form.get("quote") or quote["revision"] != row["revision"]
                    or quote["expires"] <= s.now() or request.form.get("assent") != "yes"):
                abort(409, "Confirm the current design, quote and demo terms.")
            recipe = json.loads(s.revision(db(), row["design"], row["revision"])["recipe"])
            validate(recipe, s.current_rules(db()))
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
    return record


@app.get("/verify/<token>")
def verify(token):
    record = public_record(token)
    return render_template("verify.html", public=True, record=record,
                           product=product_for(json.loads(record["recipe"])))


@app.get("/verify/<token>/qr")
def qr(token):
    public_record(token)
    buf = io.BytesIO()
    origin = os.environ.get("SADU_PUBLIC_ORIGIN", "").rstrip("/")
    path = url_for("verify", token=token, _external=not origin)
    image = qrcode.make(f"{origin}{path}", image_factory=SvgPathImage)
    image.save(buf)
    buf.seek(0)
    return send_file(buf, mimetype="image/svg+xml")
