import hashlib
import hmac
import io
import json
import mimetypes
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import time_ns
from urllib.parse import parse_qs, urlsplit

import click
import qrcode
from qrcode.image.svg import SvgPathImage
from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, send_file, session, url_for)
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

import inspection
from addresses import init_addresses, parse_delivery, validate_delivery
import store as s
from design import (COLORS, DEFAULT_PRODUCT, LETTER_LIMITS, MOTIFS, POLICY, PRODUCTS, ROUTES, SHIPPING_BASE, shipping_fee,
                    DesignError, draft_recipe, encode, product_for, starter, studio_products,
                    validate, worksheet)

# The slim deployment image doesn't include a system MIME database.
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("application/manifest+json", ".webmanifest")
app = Flask(__name__)
public_origin = os.environ.get("SADU_PUBLIC_ORIGIN", "").rstrip("/")
if public_origin:
    parsed_origin = urlsplit(public_origin)
    if (parsed_origin.scheme != "https" or not parsed_origin.netloc
            or parsed_origin.username or parsed_origin.password or parsed_origin.path
            or parsed_origin.query or parsed_origin.fragment):
        raise RuntimeError("SADU_PUBLIC_ORIGIN must be a bare HTTPS origin, such as https://studio.example")
app.config["PAYOUTS_ENABLED"] = not public_origin
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=bool(public_origin), SESSION_REFRESH_EACH_REQUEST=False,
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

# Provision the Operations account on a new deployment when configured.
bootstrap_password = os.environ.get("SADU_OPERATIONS_PASSWORD")
if bootstrap_password:
    with app.app_context(), s.write(s.database(db_path)):
        s.database(db_path).execute("""INSERT INTO accounts (id, email, password_hash, locale, created, role)
            VALUES (?, ?, ?, 'en', ?, 'operator') ON CONFLICT(email) DO NOTHING""",
            (s.uid(), s.OPERATIONS_EMAIL, generate_password_hash(bootstrap_password), s.now()))

STATES = {
    "review": ("In review", "قيد المراجعة"), "changes": ("Changes requested", "تعديلات مطلوبة"),
    "eligible": ("Ready for allocation", "جاهز للتوزيع"), "offer_open": ("Maker offer open", "العرض لدى الحرفية"),
    "waitlisted": ("Waitlisted", "قائمة الانتظار"), "offer_accepted": ("Maker confirmed", "وافقت الحرفية"),
    "quote_issued": ("Quote ready", "عرض السعر جاهز"), "ready": ("Ready to weave", "جاهز للنسج"),
    "weaving": ("Weaving", "قيد النسج"), "quality": ("Quality review", "مراجعة الجودة"),
    "dispatch_ready": ("Ready to dispatch", "جاهز للتسليم"), "dispatched": ("Dispatched / pickup", "تم الإرسال أو جاهز للاستلام"),
    "delivered": ("Delivered", "تم التسليم"), "canceled": ("Canceled", "ملغى"),
    "checkout_ready": ("Quote ready", "عرض السعر جاهز"), "payment_failed": ("Quote needs review", "راجع العرض"),
    "payment_pending": ("Payment pending", "بانتظار الدفع"),
    "paid": ("Order confirmed", "تم تأكيد الطلب"), "ready_handover": ("Ready for collection", "جاهز للاستلام"),
    "ready_pickup": ("Ready for collection", "جاهز للاستلام"),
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
    local = datetime.fromtimestamp(stamp, tz=uae)
    if session.get("locale") == "ar":
        months = "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر".split()
        return f"{local.day} {months[local.month - 1]} {local.year}، {local:%H:%M} بتوقيت الإمارات"
    return local.strftime("%d %b %Y, %H:%M GST")


def renderer_version():
    # Warp coordinates and source photographs must invalidate together even
    # when deployments preserve mtimes or update images without changing JS.
    root = Path(app.static_folder)
    digest = hashlib.sha256()
    for path in [root / "weave.js", *sorted(root.glob("*.webp")),
                 *sorted(root.glob("*-warp.png")), *sorted((root / "thumb").glob("*.*"))]:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return int.from_bytes(digest.digest()[:8], "big")


RENDERER_VERSION = renderer_version()


@app.url_defaults
def version_assets(endpoint, values):
    if endpoint != "static":
        return
    filename = values.get("filename", "")
    if filename.endswith((".css", ".js", ".webp", ".svg", ".png", ".ico")):
        # Keep reference images and the renderer on the same cache revision.
        if filename == "weave.js" or ("/" not in filename and filename.endswith((".webp", ".png"))) or filename.startswith("thumb/"):
            values["v"] = RENDERER_VERSION
            return
        path = Path(app.static_folder) / filename
        if path.is_file():
            values["v"] = path.stat().st_mtime_ns


@app.context_processor
def template_context():
    return {"tr": tr, "lang": session.get("locale", "en"), "role": session.get("role", "buyer"),
            "csrf": session.get("csrf"), "state_name": state_name, "aed": aed,
            "date": date, "products": PRODUCTS, "colors": COLORS, "motifs": MOTIFS,
            "routes": ROUTES, "shipping_base": SHIPPING_BASE, "policy": POLICY, "account": g.get("account"),
            "payouts_enabled": app.config["PAYOUTS_ENABLED"],
            "account_role": g.get("account_role", "buyer"),
            "sign_in_url": url_for("sign_in", next=request.full_path.rstrip("?"))}


def require(*roles):
    if session.get("role", "buyer") not in roles:
        abort(403)


ACCOUNT_ENDPOINTS = {
    "revise_price", "fulfilment_issue", "account_page", "sign_out", "change_view", "save", "request_quote", "orders", "seller",
    "capacity", "operator", "update_rules", "order", "command", "work_order", "checkout", "maker_earnings",
    "update_maker_name", "save_bank_details", "request_cashout",
    "account_profile", "account_password", "account_delete", "delete_design",
}


def local_destination(destination, fallback="/"):
    if destination and destination.startswith("/") and not destination.startswith("//") and "\\" not in destination:
        if not any(ord(character) < 32 for character in destination):
            return destination
    return fallback


def start_account_session(account, destination):
    role = account["role"]
    path = urlsplit(destination).path
    if role == "operator" and path in {url_for("studio"), url_for("orders"), url_for("seller")}:
        destination = url_for("operator")
    elif role == "maker" and path in {url_for("studio"), url_for("orders"), url_for("operator")}:
        destination = url_for("seller")
    # Carry a guest's delivery form through an explicit return to review only.
    review_key = session.get("review_key") if path == url_for("studio") and (
        parse_qs(urlsplit(destination).query).get("review") == ["1"]) else None
    session.clear()
    if review_key:
        session["review_key"] = review_key
    session.update(account=account["id"], buyer=account["id"], csrf=secrets.token_urlsafe(24),
                   locale=account["locale"], role=role)
    session["session_version"] = db().execute("SELECT session_version FROM accounts WHERE id=?", (account["id"],)).fetchone()[0]
    session.permanent = True
    if role == "maker":
        session["maker"] = account["id"]
    if not destination:
        destination = url_for({"buyer": "account_page", "maker": "seller", "operator": "operator"}[role])
    return redirect(destination)


def limit_attempts(scope, identity, limit, window=300):
    """Fixed-window budget shared by all workers without retaining cleartext IPs or emails."""
    stamp = s.now()
    key = hmac.new(app.secret_key.encode(), f"{scope}:{identity}".encode(), "sha256").hexdigest()
    with s.write(db()):
        db().execute("DELETE FROM request_limits WHERE expires <= ?", (stamp,))
        hits = db().execute("""INSERT INTO request_limits VALUES (?, ?, 1)
            ON CONFLICT(bucket) DO UPDATE SET hits=hits+1 RETURNING hits""", (key, stamp + window)).fetchone()[0]
    if hits > limit:
        abort(429, "Too many attempts. Please try again in a few minutes.")


@app.before_request
def session_and_expiry():
    if request.endpoint == "market.photo":
        request.max_content_length = 5 * 1024 * 1024
    if request.endpoint in {"static", "health", "verify", "qr", "robots", "sitemap"}:
        return
    account_id = session.get("account")
    g.account = db().execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone() if account_id else None
    if g.account and (g.account["email"] == f"deleted-{account_id}@invalid.local"
                      or session.get("session_version", 0) != g.account["session_version"]):
        session.clear()
        g.account = None
    if g.account:
        g.account_role = g.account["role"]
        if g.account_role == "operator" and g.account["email"].casefold() != s.OPERATIONS_EMAIL:
            g.account_role = "buyer"
        # Retire role previews in existing sessions as well as new sign-ins.
        if session.get("role") != g.account_role:
            session["role"] = g.account_role
        if g.account_role == "maker":
            if session.get("maker") != account_id:
                session["maker"] = account_id
        elif "maker" in session:
            session.pop("maker")
        if session.get("buyer") != g.account["id"]:
            session["buyer"] = g.account["id"]
        if session.get("locale") != g.account["locale"]:
            session["locale"] = g.account["locale"]
    else:
        if account_id or session.get("buyer") and db().execute(
                "SELECT 1 FROM accounts WHERE id = ?", (session["buyer"],)).fetchone():
            session.clear()
        session.setdefault("buyer", s.uid())
        if session.get("role") not in {None, "buyer"}:
            session.pop("role", None)
    session.setdefault("csrf", secrets.token_urlsafe(24))
    if request.method == "POST":
        token = request.headers.get("X-CSRF-Token") or request.form.get("csrf", "")
        if not hmac.compare_digest(token.encode(), session["csrf"].encode()):
            abort(403)
    if (request.method == "POST" and g.account and
            request.endpoint in ("market.photo", "market.retry_inspection", "request_quote")):
        limit_attempts(request.endpoint, g.account["id"], 30)
    needs_account = request.endpoint in ACCOUNT_ENDPOINTS or (
        request.endpoint == "studio" and any(request.args.get(k) for k in ("design", "order", "copy_order")))
    if needs_account and not g.account:
        if request.path.startswith("/api/"):
            abort(401, "Sign in to save designs and manage commissions.")
        destination = request.full_path.rstrip("?") if request.method == "GET" else url_for("account_page")
        return redirect(url_for("sign_in", next=destination))
    with s.write(db()):
        s.ensure_workspace(db(), session["buyer"])
    if request.endpoint in {"orders", "seller", "operator", "order", "command", "work_order"}:
        with s.write(db()):
            s.expire(db(), session["buyer"] if g.account_role == "buyer" else None)


@app.after_request
def headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data: blob:; style-src 'self'; "
        "script-src 'self'; frame-src https://www.youtube-nocookie.com; base-uri 'none'; frame-ancestors 'self'; form-action 'self'"
    )
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.endpoint == "static" and response.status_code in (200, 206, 304):
        if request.args.get("v", "").isdigit():
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif request.path.endswith((".woff2", ".ttf")):
            response.headers["Cache-Control"] = "public, max-age=86400"
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
        if ((request.endpoint not in PUBLIC_PAGES and request.endpoint not in {"robots", "sitemap"})
                or request.query_string or response.status_code >= 400):
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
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


@app.route("/sign-in", methods=["GET", "POST"])
def sign_in():
    return account_entry(request.method == "POST" and "role" in request.form and "auth_mode" not in request.form)


def import_guest_drafts(connection, account, destination):
    """Keep the account's draft when a guest brings another piece of the same type."""
    guest = session["buyer"]
    owner = account["id"]
    target = urlsplit(destination)
    params = parse_qs(target.query)
    if (account["role"] == "buyer" and target.path == url_for("studio")
            and params.get("review") == ["1"]):
        product = params.get("product", [""])[0]
        draft = connection.execute("""SELECT recipe FROM design_drafts
            WHERE workspace=? AND scope=product AND product=?""", (guest, product)).fetchone()
        if draft and progress_for(json.loads(draft["recipe"]))["completed"] == 3:
            # An explicit return to review takes priority over old progress.
            connection.execute("DELETE FROM studio_progress WHERE workspace=? AND product=?", (owner, product))
            current = connection.execute("""SELECT recipe FROM design_drafts
                WHERE workspace=? AND scope=product AND product=?""", (owner, product)).fetchone()
            if current and current["recipe"] != draft["recipe"]:
                # Retain both designs. Open the reviewed one as an independent revision.
                design = s.uid()
                connection.execute("INSERT INTO designs VALUES (?, ?, ?)", (design, owner, secrets.token_urlsafe(24)))
                connection.execute("INSERT INTO revisions VALUES (?, 1, ?)", (design, draft["recipe"]))
                destination = url_for("studio", design=design, review=1)
    connection.execute("""INSERT OR IGNORE INTO studio_progress
        SELECT ?, product, hashes, proof FROM studio_progress WHERE workspace=?""", (owner, guest))
    connection.execute("""INSERT OR IGNORE INTO design_drafts
        (workspace, scope, product, base_version, recipe, updated)
        SELECT ?, scope, product, base_version, recipe, updated FROM design_drafts
        WHERE workspace = ? AND scope = product""", (owner, guest))
    return destination


def account_entry(signup):
    requested_destination = request.values.get("next")
    destination = local_destination(requested_destination, url_for("account_page") if requested_destination else "")
    if g.account:
        return redirect(url_for("account_page"))
    if request.method == "GET":
        signup_role = "maker" if urlsplit(destination).path == url_for("seller") else "buyer"
        return render_template("auth.html", page="auth", destination=destination, email="", signup_role=signup_role, signup=signup)

    email = request.form.get("email", "").strip().casefold()
    limit_attempts("auth-ip", request.remote_addr, 120)
    limit_attempts("auth-email", email, 20)
    password = request.form.get("password", "")
    name = request.form.get("name", "").strip()
    signup_role = request.form.get("role", "buyer")
    connection = db()
    account = connection.execute("SELECT * FROM accounts WHERE email = ?", (email,)).fetchone()
    error = tr("That email and password do not match.", "البريد الإلكتروني وكلمة المرور غير متطابقين.")
    if account is None and signup:
        if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            error = tr("Enter a valid email address.", "أدخل عنوان بريد إلكتروني صالحاً.")
        elif email == s.OPERATIONS_EMAIL:
            error = tr("Ask your administrator to set up this Operations account.",
                       "اطلب من المسؤول إعداد حساب العمليات هذا.")
        elif signup_role not in {"buyer", "maker"}:
            error = tr("Choose Buyer or Weaver to create an account.", "اختر حساب مشتري أو حرفية لإنشاء حساب.")
        elif not name or len(name) > 100:
            error = tr("Enter your name (up to 100 characters).", "أدخل اسمك بما لا يزيد على ١٠٠ حرف.")
        elif not 8 <= len(password) <= 128:
            error = tr("Use a password between 8 and 128 characters.", "استخدم كلمة مرور من ٨ إلى ١٢٨ حرفاً.")
        else:
            password_hash = generate_password_hash(password)
            locale = session.get("locale", "en")
            with s.write(connection):
                # Keep the existing designs and commissions linked to the guest workspace.
                account_id = session["buyer"]
                if connection.execute("SELECT 1 FROM accounts WHERE id = ?", (account_id,)).fetchone():
                    account_id = s.uid()
                created = connection.execute("""INSERT INTO accounts (id, email, password_hash, locale, created, role, name)
                    VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(email) DO NOTHING""",
                    (account_id, email, password_hash, locale, s.now(), signup_role, name)).rowcount == 1
                if created and signup_role == "maker":
                    # Use a display name that never exposes the sign-in email on provenance records.
                    connection.execute("""INSERT INTO makers
                        (id, name, capacity, baseline, min_payout, paused, skills)
                        VALUES (?, ?, 8, 0, 0, 0, ?)""",
                        (account_id, name, ",".join((*MOTIFS, "woven_text"))))
            if created:
                response = start_account_session({"id": account_id, "locale": locale, "role": signup_role}, destination)
                if signup_role == "buyer":
                    session["claim_browser_drafts"] = True
                return response
            # Another request created this email while the password was being hashed.
            account = connection.execute("SELECT * FROM accounts WHERE email = ?", (email,)).fetchone()

    if account is not None and 0 < len(password) <= 128 and check_password_hash(account["password_hash"], password):
        with s.write(connection):
            destination = import_guest_drafts(connection, account, destination)
        return start_account_session(account, destination)
    return render_template("auth.html", page="auth", destination=destination, email=email, signup_role=signup_role,
                           error=error, signup=signup, name=name), 400


@app.route("/register", methods=["GET", "POST"])
def register():
    return account_entry(True)


@app.cli.command("set-operations-password")
@click.password_option(confirmation_prompt=True, envvar="SADU_OPERATIONS_PASSWORD")
def set_operations_password(password):
    """Set the password for the reserved Operations account."""
    if not 8 <= len(password) <= 128:
        raise click.BadParameter("Use 8 to 128 characters.", param_hint="password")
    password_hash = generate_password_hash(password)
    with s.write(db()):
        db().execute("""INSERT INTO accounts (id, email, password_hash, locale, created, role)
            VALUES (?, ?, ?, 'en', ?, 'operator')
            ON CONFLICT(email) DO UPDATE SET password_hash = excluded.password_hash, role = excluded.role, session_version=session_version+1""",
            (s.uid(), s.OPERATIONS_EMAIL, password_hash, s.now()))
    click.echo(f"Operations password set for {s.OPERATIONS_EMAIL}.")


@app.post("/sign-out")
def sign_out():
    locale = session.get("locale", "en")
    session.clear()
    session["locale"] = locale
    return redirect(url_for("sign_in"))


@app.get("/account")
def account_page():
    section = request.args.get("section", "profile")
    if section == "designs":
        return redirect(url_for("account_page") if g.account_role == "maker" else url_for("orders", _anchor="saved-title"))
    if section not in {"profile", "security", "payouts", "support", "delete"}:
        abort(404)
    if section == "payouts" and g.account_role != "maker":
        abort(404)
    workspace = session["buyer"]
    bank = db().execute("SELECT * FROM weaver_bank_details WHERE maker = ?", (workspace,)).fetchone() if g.account_role == "maker" else None
    pending = db().execute("SELECT 1 FROM cashout_requests WHERE maker = ? AND status = 'pending'", (workspace,)).fetchone() if g.account_role == "maker" else None
    return render_template("account.html", page="account", section=section, bank=bank, pending=pending)


@app.post("/account/profile")
def account_profile():
    name = request.form.get("name", "").strip()
    if not name or len(name) > 100:
        raise DesignError("Enter your name (up to 100 characters).")
    with s.write(db()):
        db().execute("UPDATE accounts SET name = ? WHERE id = ?", (name, g.account["id"]))
        if g.account_role == "maker":
            db().execute("UPDATE makers SET name = ? WHERE id = ?", (name, g.account["id"]))
    flash(tr("Name updated.", "تم تحديث الاسم."))
    return redirect(url_for("account_page", section="profile"))


@app.post("/account/security")
def account_password():
    limit_attempts("password", g.account["id"], 10)
    current = request.form.get("current_password", "")
    new = request.form.get("new_password", "")
    if not check_password_hash(g.account["password_hash"], current):
        raise DesignError("Your current password is incorrect.")
    if not 8 <= len(new) <= 128 or new != request.form.get("confirm_password", ""):
        raise DesignError("Use matching passwords between 8 and 128 characters.")
    with s.write(db()):
        updated = db().execute("""UPDATE accounts SET password_hash=?, session_version=session_version+1
            WHERE id=? AND session_version=? RETURNING session_version""",
            (generate_password_hash(new), g.account["id"], g.account["session_version"])).fetchone()
        if not updated:
            abort(409)
        session["session_version"] = updated[0]
    session["csrf"] = secrets.token_urlsafe(24)
    flash(tr("Password updated.", "تم تحديث كلمة المرور."))
    return redirect(url_for("account_page", section="security"))


@app.post("/account/delete")
def account_delete():
    if g.account_role == "operator":
        abort(403)
    limit_attempts("password", g.account["id"], 10)
    if not check_password_hash(g.account["password_hash"], request.form.get("password", "")) or request.form.get("confirm") != "DELETE":
        raise DesignError("Enter your password and type DELETE to confirm.")
    account_id = g.account["id"]
    with s.write(db()):
        active = db().execute("SELECT 1 FROM orders WHERE buyer = ? AND state NOT IN ('delivered', 'canceled') LIMIT 1", (account_id,)).fetchone()
        work = db().execute("SELECT 1 FROM offers WHERE maker = ? AND state IN ('open', 'accepted') LIMIT 1", (account_id,)).fetchone()
        cashout = db().execute("SELECT 1 FROM cashout_requests WHERE maker = ? AND status = 'pending' LIMIT 1", (account_id,)).fetchone()
        if active or work or cashout:
            abort(409, "Complete active orders and cash-out requests before deleting your account.")
        db().execute("DELETE FROM studio_progress WHERE workspace = ?", (account_id,))
        db().execute("DELETE FROM design_drafts WHERE workspace = ?", (account_id,))
        db().execute("DELETE FROM weaver_bank_details WHERE maker = ?", (account_id,))
        db().execute("DELETE FROM market_activity_read WHERE account = ?", (account_id,))
        db().execute("UPDATE market_messages SET body = '[Deleted]' WHERE sender = ?", (account_id,))
        db().execute("UPDATE makers SET name = 'Former weaver', paused = 1 WHERE id = ?", (account_id,))
        db().execute("UPDATE accounts SET email = ?, name = '', password_hash = ?, role = 'buyer' WHERE id = ?",
                     (f"deleted-{account_id}@invalid.local", generate_password_hash(secrets.token_urlsafe(32)), account_id))
    session.clear()
    return redirect(url_for("story"))


@app.post("/view/<view>")
def change_view(view):
    # Reject stale switcher forms without changing the signed-in account.
    abort(403)


@app.post("/language")
def language():
    session["locale"] = "ar" if session.get("locale") != "ar" else "en"
    if g.account:
        with s.write(db()):
            db().execute("UPDATE accounts SET locale = ? WHERE id = ?", (session["locale"], g.account["id"]))
    back = local_destination(request.form.get("back"))
    for endpoint, path in PUBLIC_PAGES.items():
        if back == path:
            return redirect(url_for(endpoint.removesuffix("_ar") + ("_ar" if session["locale"] == "ar" else "")))
    return redirect(back)


def reconcile_legacy_payment(row):
    """Previously simulated orders need a real receipt before production.

    Project the pending status without rewriting the existing order or history.
    Orders already in production or completed retain their original stage.
    """
    if row and row["marketplace"] and row["state"] == "paid" and row["payment_state"] != "recorded":
        return {**row, "state": "payment_pending"}
    return row


def scoped_order(order_id):
    order = reconcile_legacy_payment(s.order_row(db(), order_id))
    if not order:
        abort(404)
    role = session.get("role", "buyer")
    if role == "buyer" and order["buyer"] == session["buyer"]:
        return order
    if role == "operator":
        return order
    if role == "maker":
        offer = s.live_offer(db(), order_id, session.get("maker"))
        if offer and offer["maker"] == session.get("maker"):
            return order
    abort(404)


def design_view(row, order_id=None, exact=False, route="pickup", product_key=DEFAULT_PRODUCT, copy=False):
    rules = s.workspace_rules_for(db(), session["buyer"])
    recipe = json.loads(row["recipe"]) if row else starter(rules, product_key)
    recipe.setdefault("product", DEFAULT_PRODUCT)
    recipe["locale"] = session.get("locale", "en")
    owned = row if not copy else None
    workspace = session["buyer"]
    draft = None
    if not exact and not copy:
        if owned:
            draft = db().execute("""SELECT recipe FROM design_drafts
                WHERE workspace = ? AND scope = ? AND base_version = ?""",
                (workspace, draft_scope(recipe["product"], owned["id"], order_id), owned["version"])).fetchone()
        elif "product" in request.args:
            draft = db().execute("""SELECT recipe FROM design_drafts
                WHERE workspace = ? AND scope = product AND product = ?""", (workspace, product_key)).fetchone()
        else:
            draft = db().execute("""SELECT recipe FROM design_drafts WHERE workspace = ? AND scope = product
                ORDER BY updated DESC, rowid DESC LIMIT 1""", (workspace,)).fetchone()
    # The selected draft drives both first paint and the live editor. Keep
    # unrelated drafts out of the page, including their personal inscriptions.
    if draft:
        recipe = json.loads(draft["recipe"])
        recipe.setdefault("product", DEFAULT_PRODUCT)
        recipe["locale"] = session.get("locale", "en")
    order_delivery = s.order_row(db(), order_id) if order_id else None
    return render_template("studio.html", page="studio", product=product_for(recipe), boot={
        "recipe": recipe, "letterLimits": LETTER_LIMITS, "starter": starter(rules, recipe["product"]), "rules": rules, "colors": COLORS,
        "motifs": MOTIFS, "product": studio_products()[recipe["product"]], "design": owned["id"] if owned else None,
        "version": owned["version"] if owned else None, "resume": owned["resume"] if owned else None,
        "order": order_id, "loaded": bool(row), "exact": exact, "route": route, "draft": bool(draft),
        "reviewKey": session.setdefault("review_key", secrets.token_urlsafe(16)),
        "shippingRegion": order_delivery["shipping_region"] if order_delivery else None,
        "deliverySnapshot": json.loads(order_delivery["address_snapshot"]) if order_delivery and order_delivery["address_snapshot"] else None,
        "authenticated": bool(g.account),
        "claimBrowserDrafts": session.get("claim_browser_drafts", False),
        "accountRequired": url_for("register"), "draftUrl": url_for("save_draft"),
        "locale": recipe["locale"], "csrf": session["csrf"], "studioUrl": url_for("studio"),
    })


SITE = public_origin or "https://sadustudio.falak.me"
PUBLIC_PAGES = {"story": "/", "shop": "/shop", "story_ar": "/ar", "shop_ar": "/ar/shop"}


@app.get("/robots.txt")
def robots():
    return app.response_class(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n", mimetype="text/plain")


@app.get("/sitemap.xml")
def sitemap():
    from xml.etree import ElementTree as ET
    root = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for path in PUBLIC_PAGES.values():
        ET.SubElement(ET.SubElement(root, "url"), "loc").text = SITE + path
    return app.response_class(ET.tostring(root, encoding="utf-8", xml_declaration=True),
                              mimetype="application/xml")


@app.get("/shop/")
@app.get("/ar/shop/")
@app.get("/ar/")
def storefront_slash():
    return redirect(request.path.rstrip("/"), 301)


@app.get("/", endpoint="story")
@app.get("/ar", endpoint="story_ar")
@app.get("/shop", endpoint="shop")
@app.get("/ar/shop", endpoint="shop_ar")
def storefront():
    page = request.endpoint.removesuffix("_ar")
    editor = {key: request.args[key] for key in ("design", "order", "product") if request.args.get(key)}
    if editor:
        return redirect(url_for("studio", **editor))
    if request.query_string and not (page == "story" and request.query_string == b"intro=1"):
        return redirect(url_for(request.endpoint), 301)
    if request.endpoint.endswith("_ar"):
        if not g.account:
            session["locale"] = "ar"
        elif session["locale"] != "ar":
            return redirect(url_for(page))
    elif session.get("locale") == "ar":
        return redirect(url_for(page + "_ar"))
    return render_template(page + ".html", page=page, brand_origin=SITE,
                           canonical=SITE + request.path, english=SITE + PUBLIC_PAGES[page],
                           arabic=SITE + PUBLIC_PAGES[page + "_ar"])


@app.get("/studio")
def studio():
    order_id = request.args.get("order")
    design_id = request.args.get("design")
    if g.get("account_role") == "maker" and not order_id and not design_id:
        return redirect(url_for("seller"))
    if g.get("account_role") == "operator":
        return redirect(url_for("operator"))
    require("buyer")
    if request.args.get("copy_order"):
        source = scoped_order(request.args["copy_order"])
        return design_view(s.revision(db(), source["design"], source["revision"]), exact=True, copy=True)
    if order_id:
        order = scoped_order(order_id)
        if order["state"] != "changes":
            abort(409, "This commission is not waiting for design changes.")
        return design_view(s.revision(db(), order["design"]), order_id, route=order["route"])
    if design_id:
        row = s.revision(db(), design_id)
        if not row or row["buyer"] != session["buyer"] or retired(design_id):
            abort(404)
        return design_view(row)
    product_key = request.args.get("product", DEFAULT_PRODUCT)
    if product_key not in PRODUCTS:
        abort(404)
    return design_view(None, product_key=product_key)


@app.get("/resume/<token>")
def resume(token):
    if g.get("account_role") == "maker":
        return redirect(url_for("seller"))
    source = db().execute("SELECT * FROM designs WHERE resume = ?", (token,)).fetchone()
    source_version = request.args.get("r", type=int)
    if not source or retired(source["id"]):
        abort(404)
    row = s.revision(db(), source["id"], source_version)
    if not row:
        abort(404)
    require("buyer")
    if g.account and source["buyer"] == session["buyer"]:
        return design_view(row, exact=True)
    # Opening a share link loads the saved revision into an independent draft.
    return design_view(row, exact=True, copy=True)


@app.get("/api/catalogue")
def catalogue():
    public_products = studio_products()
    return {"product": public_products[DEFAULT_PRODUCT], "products": public_products,
            "motifs": MOTIFS, "colors": COLORS, "rules": s.workspace_rules_for(db(), session["buyer"])}


def retired(design):
    return db().execute("SELECT 1 FROM retired_designs WHERE design=?", (design,)).fetchone() is not None


def draft_scope(product, design=None, order=None):
    if order:
        return f"order:{order}"
    return f"design:{design}" if design else product


@app.post("/api/drafts")
def save_draft():
    require("buyer")
    payload = body()
    recipe = draft_recipe(payload.get("recipe"))
    design, order, version = (payload.get(key) for key in ("design", "order", "version"))
    if ((design is not None and (not isinstance(design, str) or not re.fullmatch(r"[0-9a-f]{32}", design)))
            or (order is not None and (not isinstance(order, str) or not re.fullmatch(r"[0-9a-f]{32}", order)))):
        abort(400)
    workspace = session["buyer"]
    with s.write(db()):
        if design or order:
            if not g.account:
                abort(401)
            if order:
                commission = scoped_order(order)
                if commission["design"] != design or commission["state"] != "changes":
                    abort(409, "The commission is not awaiting this revision.")
            current = s.revision(db(), design)
            if not current or current["buyer"] != workspace or (not order and retired(design)):
                abort(404)
            if type(version) is not int or current["version"] != version:
                abort(409, "A newer design revision exists. Reopen the saved design to continue.")
        else:
            version = None
        scope = draft_scope(recipe["product"], design, order)
        now_ms = time_ns() // 1_000_000
        edited_at = payload.get("edited_at")
        if type(edited_at) is not int or abs(edited_at - now_ms) > 300_000:
            edited_at = now_ms
        saved = db().execute("""INSERT INTO design_drafts VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(workspace, scope) DO UPDATE SET product = excluded.product,
                base_version = excluded.base_version, recipe = excluded.recipe, updated = excluded.updated
            WHERE excluded.updated >= design_drafts.updated""",
                             (workspace, scope, recipe["product"], version, encode(recipe), edited_at))
        if not saved.rowcount:
            abort(409, "A more recent draft is already saved.")
    return "", 204


def clear_matching_draft(payload, recipe):
    scope = draft_scope(recipe["product"], payload.get("design"), payload.get("order"))
    try:
        draft = draft_recipe(payload["recipe"])
    except DesignError:
        return
    db().execute("""DELETE FROM design_drafts WHERE workspace = ? AND scope = ?
        AND base_version IS ? AND recipe = ?""",
                 (session["buyer"], scope, payload.get("version"), encode(draft)))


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
        if retired(design_id):
            # Only an active order revision may bring a deleted design back.
            order_id = payload.get("order")
            if not isinstance(order_id, str):
                abort(404)
            order = scoped_order(order_id)
            if order["design"] != design_id or order["state"] != "changes":
                abort(409)
            db().execute("DELETE FROM retired_designs WHERE design=?", (design_id,))
        if row["recipe"] == raw:
            clear_matching_draft(payload, recipe)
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
    clear_matching_draft(payload, recipe)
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


def stage_hashes(recipe):
    # Locale affects the interface only. Each step depends on the preceding choices.
    fields = ("product", "product_version", "rules_version", "palette", "bands",
              "inscription", "inscription_band")
    return [hashlib.sha256(encode([recipe.get(k) for k in fields[:n]]).encode()).hexdigest()
            for n in (4, 5, 7)]


def progress_for(recipe, payload=None):
    row = db().execute("SELECT * FROM studio_progress WHERE workspace=? AND product=?",
                       (session["buyer"], recipe["product"])).fetchone()
    if not row or (payload is not None and payload.get("proof") != row["proof"]):
        return {"completed": 0, "proof": None}
    completed = 0
    for saved, current in zip(json.loads(row["hashes"]), stage_hashes(recipe)):
        if saved != current:
            break
        completed += 1
    return {"completed": completed, "proof": row["proof"] if completed else None}


@app.post("/api/studio/progress")
def studio_progress():
    require("buyer")
    return progress_for(draft_recipe(body().get("recipe")))


@app.post("/api/studio/advance")
def advance_studio():
    require("buyer")
    payload = body()
    stage = payload.get("stage")
    if type(stage) is not int or not 1 <= stage <= 3:
        abort(400)
    recipe = draft_recipe(payload.get("recipe"))
    with s.write(db()):
        if stage > 1:
            raw = payload["recipe"]
            if stage == 2:
                raw = {**raw, "inscription": "", "inscription_band": None}
            recipe = validate(raw, s.workspace_rules_for(db(), session["buyer"]))
            if progress_for(recipe, payload)["completed"] < stage - 1:
                raise DesignError("Complete the previous design steps first.")
        if stage == 3 and not recipe["inscription"] and payload.get("no_lettering") is not True:
            raise DesignError("Add lettering or choose to continue without it.")
        proof = secrets.token_urlsafe(32)
        db().execute("""INSERT INTO studio_progress(workspace, product, hashes, proof)
            VALUES (?, ?, ?, ?) ON CONFLICT(workspace, product) DO UPDATE SET
            hashes=excluded.hashes, proof=excluded.proof""",
            (session["buyer"], recipe["product"], encode(stage_hashes(recipe)[:stage]), proof))
    return {"completed": stage, "proof": proof}


def save_snapshot(order_id, route, payload):
    snapshot = encode(validate_delivery(dict(payload))[0]) if route != "pickup" else None
    db().execute("UPDATE orders SET address_snapshot=? WHERE id=?", (snapshot, order_id))


@app.post("/api/quote-requests")
def request_quote():
    require("buyer")
    payload = body()
    payload.setdefault("route", "pickup")
    route, address, region = parse_delivery(payload)
    if route == "international" and payload.get("shipping_region", region) != region:
        raise DesignError("Choose an international shipping region.")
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
        recipe = validate(payload.get("recipe"), s.workspace_rules_for(db(), session["buyer"]))
        if progress_for(recipe, payload)["completed"] != 3:
            raise DesignError("Review all three design steps before requesting a commission.")
        db().execute("DELETE FROM studio_progress WHERE workspace=? AND product=?",
                     (session["buyer"], recipe["product"]))
        row = save_design(payload)
        order_id = payload.get("order")
        if order_id:
            if not isinstance(order_id, str):
                abort(400)
            existing = scoped_order(order_id)
            if existing["state"] != "changes" or existing["design"] != row["id"]:
                abort(409, "The commission is not awaiting this revision.")
            db().execute("""UPDATE orders SET revision = ?, route = ?, delivery_address = ?, shipping_region = ?, cycle = cycle + 1,
                            review_note = NULL, attribution = 0 WHERE id = ?""",
                         (row["version"], route, address or None, region, order_id))
            if existing["marketplace"]:
                s.change(db(), order_id, "eligible", "buyer", "A design was resubmitted.")
                s.match_pending(db())
            else:
                s.change(db(), order_id, "review", "buyer", "A design was resubmitted for review.")
        else:
            order_id = s.uid()
            db().execute("""INSERT INTO orders
                (id, buyer, design, revision, route, state, created, submission_key, marketplace, delivery_address, shipping_region)
                VALUES (?, ?, ?, ?, ?, 'eligible', ?, ?, 1, ?, ?)""",
                         (order_id, session["buyer"], row["id"], row["version"], route,
                          s.now(), submission_key, address or None, region))
            s.change(db(), order_id, "eligible", "buyer", "Design request submitted.")
            s.match_pending(db())
        save_snapshot(order_id, route, payload)
    return {"url": url_for("order", order_id=order_id)}


def library_rows(owner):
    drafts = db().execute("""SELECT d.scope AS id, d.product, d.recipe, d.updated, d.base_version
        FROM design_drafts d WHERE d.workspace = ? ORDER BY d.updated DESC, d.scope""", (owner,)).fetchall()
    saved = db().execute("""SELECT designs.id, revisions.version, revisions.recipe, d.updated
        FROM designs JOIN revisions ON designs.id = revisions.design
        LEFT JOIN design_drafts d ON d.workspace=designs.buyer AND d.scope='design:' || designs.id
        WHERE designs.buyer = ? AND designs.id NOT IN (SELECT design FROM retired_designs)
        AND revisions.version = (SELECT MAX(version) FROM revisions WHERE design = designs.id)
        ORDER BY designs.rowid DESC""", (owner,)).fetchall()
    return {"drafts": drafts, "saved": saved}


def library_stamp(rows):
    # Bind confirmation to what was shown, including any edits in a second tab.
    return hashlib.sha256(encode([tuple(row) for row in rows]).encode()).hexdigest()


@app.post("/orders/designs/delete")
def delete_design():
    require("buyer")
    owner = g.account["id"]
    kind = request.form.get("kind")
    target = request.form.get("target")
    if kind not in ("drafts", "saved") or not target or request.form.get("confirm") != "delete":
        abort(400)
    with s.write(db()):
        rows = [row for row in library_rows(owner)[kind] if target in ("all", row["id"])]
        if not rows:
            abort(404)
        if library_stamp(rows) != request.form.get("stamp"):
            abort(409, tr("Your designs changed. Refresh and review them before deleting.",
                          "تغيّرت تصاميمك. حدّث الصفحة وراجعها قبل الحذف."))
        for row in rows:
            key = row["id"]
            scope = key if kind == "drafts" else draft_scope(None, key)
            db().execute("DELETE FROM design_drafts WHERE workspace=? AND scope=?", (owner, scope))
            if kind == "drafts":
                continue
            if db().execute("SELECT 1 FROM orders WHERE design=?", (key,)).fetchone():
                # Keep the immutable source for production, revisions and public records.
                # Retire all old share URLs, including if the owner later saves a revision.
                db().execute("UPDATE designs SET resume=? WHERE id=?", (secrets.token_urlsafe(24), key))
                db().execute("INSERT INTO retired_designs VALUES (?)", (key,))
            else:
                db().execute("DELETE FROM revisions WHERE design=?", (key,))
                db().execute("DELETE FROM designs WHERE id=?", (key,))
    flash(tr("Drafts updated.", "تم تحديث المسودات.") if kind == "drafts"
          else tr("Saved designs updated.", "تم تحديث التصاميم المحفوظة."))
    return redirect(url_for("orders", _anchor="designs"), code=303)


def library_view(kind, rows):
    items = []
    for row in rows:
        recipe = json.loads(row["recipe"])
        key = row["id"]
        target = {"design": key}
        note = tr("Revision", "الإصدار") + " " + str(row["version"]) if kind == "saved" else tr("Continue", "تابع")
        if kind == "drafts":
            scope, _, ref = key.partition(":")
            if scope == "design":
                target = {"design": ref}
                note = tr("Unsaved edits", "تعديلات غير محفوظة")
            elif scope == "order":
                target = {"order": ref}
                note = tr("Order", "طلب") + " " + ref[:8].upper()
            else:
                target = {"product": key}
        elif row["updated"] is not None:
            note += tr(" · Draft in progress", " · مسودة قيد التعديل")
        items.append({"id": key, "recipe": recipe, "product": product_for(recipe), "note": note,
                      "url": url_for("studio", **target), "stamp": library_stamp([row])})
    return {"entries": items, "stamp": library_stamp(rows)}


@app.get("/orders")
def orders():
    require("buyer")
    rows = db().execute("SELECT * FROM orders WHERE buyer = ? ORDER BY created DESC",
                        (session["buyer"],)).fetchall()
    library = {kind: library_view(kind, entries) for kind, entries in library_rows(session["buyer"]).items()}
    return render_template("dashboard.html", page="orders", rows=with_products(rows), library=library)


def with_products(rows):
    recipes = s.order_recipes(db(), [row["id"] for row in rows])
    return [{**reconcile_legacy_payment(row), "product": product_for(recipes[row["id"]]), "recipe": recipes[row["id"]]}
            for row in rows]


def maker_profile():
    require("maker")
    return db().execute("SELECT * FROM makers WHERE id = ?", (g.account["id"],)).fetchone()


@app.get("/maker")
def seller():
    maker = maker_profile()
    rows = db().execute("""SELECT orders.*, offers.payout, offers.hours, offers.expires,
        offers.state AS offer_state FROM orders
        JOIN offers ON offers.order_id = orders.id
        WHERE offers.maker = ? AND offers.state IN ('open', 'accepted', 'complete')
        ORDER BY orders.created DESC""", (maker["id"],)).fetchall()
    return render_template("weaver_dashboard.html", page="maker", rows=with_products(rows), maker=maker,
                           used=s.usage(db(), maker, s.now()))


@app.get("/maker/earnings")
def maker_earnings():
    maker = maker_profile()
    rows = db().execute("""SELECT orders.*, offers.payout, offers.hours, offers.state AS offer_state
        FROM orders JOIN offers ON offers.order_id = orders.id
        WHERE offers.maker = ? AND offers.state IN ('open','accepted','complete')
        ORDER BY orders.created DESC""", (maker["id"],)).fetchall()
    credit = db().execute("SELECT COALESCE(SUM(amount),0) FROM earnings_credit WHERE maker=?", (maker["id"],)).fetchone()[0]
    expected = sum(row["payout"] for row in rows if row["offer_state"] == "accepted"
                   and not db().execute("SELECT 1 FROM earnings_credit WHERE order_id = ?", (row["id"],)).fetchone())
    bank = db().execute("SELECT * FROM weaver_bank_details WHERE maker = ?", (maker["id"],)).fetchone()
    pending = db().execute("SELECT * FROM cashout_requests WHERE maker = ? AND status = 'pending'", (maker["id"],)).fetchone()
    requested = db().execute("SELECT COALESCE(SUM(amount), 0) FROM cashout_requests WHERE maker = ? AND status IN ('pending', 'paid')", (maker["id"],)).fetchone()[0]
    return render_template("weaver_earnings.html", page="maker_earnings", maker=maker,
                           earnings=with_products(rows), total=credit, expected=expected, bank=bank, pending=pending,
                           paid_total=db().execute("SELECT COALESCE(SUM(amount),0) FROM cashout_requests WHERE maker=? AND status='paid'", (maker["id"],)).fetchone()[0],
                           available=max(0, credit - requested), can_cashout=app.config["PAYOUTS_ENABLED"])


@app.post("/maker/name")
def update_maker_name():
    require("maker")
    if g.account_role != "maker":
        abort(403)
    name = request.form.get("name", "").strip()
    if not name or len(name) > 100:
        raise DesignError("Enter your name (up to 100 characters).")
    with s.write(db()):
        db().execute("UPDATE accounts SET name = ? WHERE id = ?", (name, g.account["id"]))
        db().execute("UPDATE makers SET name = ? WHERE id = ?", (name, g.account["id"]))
    flash(tr("Name updated.", "تم تحديث الاسم."))
    return redirect(url_for("seller"))


@app.post("/maker/bank-details")
def save_bank_details():
    if not app.config["PAYOUTS_ENABLED"]:
        abort(403)
    require("maker")
    if g.account_role != "maker":
        abort(403)
    holder = request.form.get("account_holder", "").strip()
    bank_name = request.form.get("bank_name", "").strip()
    iban = re.sub(r"\s+", "", request.form.get("iban", "")).upper()
    if not holder or len(holder) > 100 or not bank_name or len(bank_name) > 100 or not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}", iban):
        raise DesignError("Enter the account holder, bank name and a valid IBAN.")
    with s.write(db()):
        if db().execute("SELECT 1 FROM cashout_requests WHERE maker = ? AND status = 'pending'", (g.account["id"],)).fetchone():
            abort(409, "Bank details cannot be changed while a cash-out request is pending.")
        db().execute("""INSERT INTO weaver_bank_details (maker, account_holder, bank_name, iban, updated)
            VALUES (?, ?, ?, ?, ?) ON CONFLICT(maker) DO UPDATE SET account_holder = excluded.account_holder,
            bank_name = excluded.bank_name, iban = excluded.iban, updated = excluded.updated""",
            (g.account["id"], holder, bank_name, iban, s.now()))
    flash(tr("Bank details saved.", "تم حفظ التفاصيل البنكية."))
    if request.form.get("return_to") == "settings":
        return redirect(url_for("account_page", section="payouts"))
    return redirect(url_for("maker_earnings"))


@app.post("/maker/cashout")
def request_cashout():
    if not app.config["PAYOUTS_ENABLED"]:
        abort(403)
    require("maker")
    if g.account_role != "maker":
        abort(403)
    maker_id = g.account["id"]
    with s.write(db()):
        if not db().execute("SELECT 1 FROM weaver_bank_details WHERE maker = ?", (maker_id,)).fetchone():
            raise DesignError("Add your bank details before requesting a cash out.")
        if db().execute("SELECT 1 FROM cashout_requests WHERE maker = ? AND status = 'pending'", (maker_id,)).fetchone():
            return redirect(url_for("maker_earnings"))
        total = db().execute("SELECT COALESCE(SUM(amount), 0) FROM earnings_credit WHERE maker = ?", (maker_id,)).fetchone()[0]
        paid = db().execute("SELECT COALESCE(SUM(amount), 0) FROM cashout_requests WHERE maker = ? AND status IN ('pending', 'paid')", (maker_id,)).fetchone()[0]
        if total <= paid:
            raise DesignError("There are no earnings available to cash out.")
        db().execute("INSERT INTO cashout_requests VALUES (?, ?, ?, 'pending', ?)", (s.uid(), maker_id, total - paid, s.now()))
    flash(tr("Cash-out request recorded for review.", "تم تسجيل طلب السحب للمراجعة."))
    return redirect(url_for("maker_earnings"))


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
        maker = maker_profile()
        used = s.usage(db(), maker, s.now())
        if hours < used and hours < maker["capacity"]:
            raise DesignError("Keep capacity at or above committed hours, or pause new offers.")
        paused = int("paused" in request.form)
        db().execute("UPDATE makers SET capacity = ?, paused = ? WHERE id = ?", (hours, paused, maker["id"]))
        s.match_pending(db())
    flash(tr("Capacity updated.", "تم تحديث السعة."))
    return redirect(url_for("seller"))


def quote_components(product, item, maker_payout):
    # These shares model the demo rate card and do not represent local prices.
    materials = (product["item"] * 18 + 50) // 100
    packaging = (product["item"] * 5 + 50) // 100
    coordination_fee = item - maker_payout - materials - packaging
    return {"maker_payout": maker_payout, "materials": materials,
            "packaging": packaging, "coordination_fee": coordination_fee}


def _credit_earnings(row):
    offer = s.live_offer(db(), row["id"])
    if not offer:
        return
    db().execute("INSERT OR IGNORE INTO earnings_credit (order_id, maker, amount, created) VALUES (?, ?, ?, ?)",
                 (row["id"], offer["maker"], offer["payout"], s.now()))
    db().execute("UPDATE offers SET state = 'complete' WHERE order_id = ? AND state = 'accepted'", (row["id"],))


@app.get("/operator")
def operator():
    if g.account_role != "operator":
        abort(403)
    session["role"] = "operator"
    workspace = session["buyer"]
    rows = db().execute("SELECT * FROM orders ORDER BY created DESC").fetchall()
    makers = s.registered_makers(db())
    return render_template("dashboard.html", page="operator", rows=with_products(rows),
                           rules=s.workspace_rules_for(db(), workspace),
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
        workspace = session["buyer"]
        current = s.workspace_rules_for(db(), workspace)
        new_rules = {**limits, "motifs": available, "allow_text": "allow_text" in request.form,
                     "version": current["version"] + 1}
        db().execute("INSERT INTO workspace_rules VALUES (?, ?, ?)",
                     (workspace, new_rules["version"], encode(new_rules)))
    flash(tr("Published a new studio rules version.", "تم نشر إصدار جديد لقواعد الاستوديو."))
    return redirect(url_for("operator"))


def customer_timeline(row, events):
    """Project persisted transitions into milestones without exposing audit notes."""
    labels = {
        "requested": tr("Commission requested", "تم تقديم الطلب"),
        "matching": tr("Matching started", "بدأ البحث عن حرفية"),
        "changes": tr("Design changes requested", "طُلب تعديل التصميم"),
        "resubmitted": tr("Revised design submitted", "تم تقديم التصميم المعدّل"),
        "offer_accepted": tr("Weaver accepted", "قبلت الحرفية الطلب"),
        "quote_issued": tr("Quote sent", "تم إرسال عرض السعر"),
        "revised": tr("Quote revised", "تم تعديل عرض السعر"),
        "approved": tr("Quote approved", "تمت الموافقة على العرض"),
        "receipt": tr("Payment received", "تم استلام الدفعة"),
        "weaving": tr("Making started", "بدأ النسج"),
        "rework": tr("Returned for adjustments", "أُعيدت القطعة للتعديل"),
        "quality": tr("Submitted for quality review", "أُرسلت القطعة لفحص الجودة"),
        "ready_handover": tr("Finishing checks completed", "اكتملت فحوص التشطيب"),
        "dispatch_ready": tr("Quality review completed", "اكتمل فحص الجودة"),
        "ready_pickup": tr("Ready for pickup", "جاهزة للاستلام"),
        "dispatched": tr("Dispatched", "تم الشحن"),
        "held": tr("Handover paused", "عُلّق التسليم"),
        "resolved": tr("Handover resumed", "استؤنف التسليم"),
        "delivered": tr("Receipt confirmed", "تأكّد الاستلام"),
        "collected": tr("Pickup confirmed", "تأكّد الاستلام من الموقع"),
        "canceled": tr("Commission canceled", "أُلغي الطلب"),
    }
    actors = {"buyer": tr("You", "أنت"), "maker": tr("Weaver", "الحرفية")}
    timeline = []

    def add(key, at, actor):
        if key in labels and (not timeline or timeline[-1]["key"] != key or key == "revised"):
            timeline.append({"key": key, "title": labels[key], "at": at,
                             "actor": actors.get(actor, tr("Studio", "الاستوديو"))})

    add("requested", row["created"], "buyer")
    quoted = False
    for event in events:
        key, actor, note = event["state"], event["actor"], event["note"] or ""
        if actor == "operator" and note == "Public record revoked.":
            continue
        if key in ("ready_pickup", "dispatched", "ready_handover") and note.startswith("Fulfilment "):
            key = "held" if note.startswith("Fulfilment report:") else "resolved"
        elif key in ("eligible", "offer_open", "waitlisted"):
            if timeline[-1]["key"] == "changes" and actor == "buyer":
                add("resubmitted", event["at"], actor)
            key, actor = "matching", "system"
        elif key == "review" and actor == "buyer" and timeline[-1]["key"] == "changes":
            key = "resubmitted"
        elif key == "quote_issued":
            key = "revised" if quoted else key
            quoted = True
        elif key in ("ready", "payment_pending") and actor == "buyer":
            key = "approved"
        elif key == "paid" and actor == "operator" and row["payment_state"] == "recorded":
            if db().execute("SELECT 1 FROM payment_receipts WHERE order_id=?", (row["id"],)).fetchone():
                key = "receipt"
        elif key == "weaving" and actor == "operator":
            key = "rework"
        elif row["route"] == "pickup":
            key = {"delivered": "collected", "dispatched": "ready_pickup"}.get(key, key)
        add(key, event["at"], actor)
    return timeline


@app.get("/orders/<order_id>")
def order(order_id):
    row = scoped_order(order_id)
    recipe = json.loads(s.revision(db(), row["design"], row["revision"])["recipe"])
    product = product_for(recipe)
    events = db().execute("SELECT * FROM events WHERE order_id = ? ORDER BY at, id", (order_id,)).fetchall()
    if session.get("role", "buyer") == "buyer":
        events = customer_timeline(row, events)
    offer = s.live_offer(db(), order_id, session.get("maker") if session.get("role") == "maker" else None)
    quote = s.latest_quote(db(), order_id)
    record = db().execute("SELECT * FROM records WHERE order_id = ?", (order_id,)).fetchone()
    if session.get("role") == "maker":
        report = (inspection.report_for(db(), row)
                  if g.account_role == "maker" and offer and offer["state"] in ("accepted", "complete") else None)
        return render_template("weaver_order.html", page="commission", row=row, events=events, offer=offer, quote=quote,
                               record=record, recipe=recipe, product=product, item=product["item"], inspection=report,
                               delivery=s.draft_delivery(row), photo_available=marketplace_services.has_photo(db(), order_id))
    matching_log = db().execute(
        "SELECT * FROM matching_attempts WHERE order_id=? ORDER BY id DESC LIMIT 30",
        (order_id,)).fetchall() if session.get("role") == "operator" else []
    delivery_estimate = shipping_fee(row["route"], item=product["item"], region=row["shipping_region"] or "world")
    return render_template("order.html", page="commission", row=row, matching_log=matching_log, events=events, offer=offer, quote=quote,
                           record=record, recipe=recipe, product=product, item=product["item"],
                           previous_quote=db().execute("SELECT * FROM quotes WHERE order_id=? ORDER BY version DESC LIMIT 1 OFFSET 1", (order_id,)).fetchone(),
                           delivery=delivery_estimate,
                           photo_available=marketplace_services.has_photo(db(), order_id))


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
        s.change(db(), order_id, "eligible", "operator", note() or "Design reviewed by Operations.")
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
        if row["marketplace"]:
            s.match_pending(db())
        else:
            db().execute("UPDATE orders SET cycle = cycle + 1 WHERE id = ?", (order_id,))
            s.allocate(db(), order_id)


def maker_action(row, action):
    order_id, state = row["id"], row["state"]
    offer = s.live_offer(db(), order_id, session.get("maker"))
    if action in {"accept", "decline", "maker_changes"}:
        expect(state, "offer_open")
        if not offer or offer["state"] != "open" or request.form.get("offer") != offer["id"] or offer["expires"] <= s.now():
            abort(409, "The offer changed or expired.")
        if row["marketplace"] and not s.valid_hold(db(), offer, s.order_recipes(db(), [order_id])[order_id], s.now()):
            abort(409, "The offer changed or expired.")
        if action == "maker_changes":
            reason = note(required=True)
            db().execute("UPDATE offers SET state = 'released' WHERE order_id = ? AND state = 'open'", (order_id,))
            db().execute("UPDATE orders SET review_note = ? WHERE id = ?", (reason, order_id))
            s.change(db(), order_id, "changes", "maker", reason)
            return
        db().execute("UPDATE offers SET state = ? WHERE id = ?",
                     ("accepted" if action == "accept" else "declined", offer["id"]))
        if action == "accept":
            db().execute("UPDATE offers SET state = 'released' WHERE order_id = ? AND state = 'open'", (order_id,))
        if action == "accept" and row["marketplace"]:
            s.change(db(), order_id, "offer_accepted", "maker", "The weaver accepted the order request.")
            recipe = json.loads(s.revision(db(), row["design"], row["revision"])["recipe"])
            product = product_for(recipe)
            delivery = shipping_fee(row["route"], product["item"], row["shipping_region"] or "world")
            components = quote_components(product, product["item"], offer["payout"])
            s.issue_quote(db(), s.order_row(db(), order_id), product["item"], delivery,
                          "Standard marketplace pricing", components, actor="system")
            s.change(db(), order_id, "checkout_ready", "system", "The accepted design and standard price are ready for checkout.")
        elif action == "accept":
            s.change(db(), order_id, "offer_accepted", "maker", "The weaver confirmed availability.")
        elif row["marketplace"]:
            s.match_pending(db())
        else:
            s.allocate(db(), order_id)
    elif action == "start":
        expect(state, "ready", "paid")
        if row["marketplace"] and state == "ready" and (
                not row["accepted_quote"] or row["payment_state"] != "not_collected"):
            abort(409)
        if row["marketplace"] and state == "paid" and not db().execute(
                "SELECT 1 FROM payment_receipts WHERE order_id=? AND quote_id=?",
                (order_id, row["accepted_quote"])).fetchone():
            abort(409)
        s.change(db(), order_id, "weaving", "maker")
    elif action == "finish":
        expect(state, "weaving")
        db().execute("UPDATE orders SET attribution = ? WHERE id = ?",
                     (int(request.form.get("attribution") == "yes"), order_id))
        if row["marketplace"]:
            if any(request.form.get(key) != "yes" for key in ("check_colors", "check_dimensions", "check_personalization", "check_finish")):
                raise DesignError("Complete each short finishing check before marking the weaving ready.")
            photo_table = db().execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='market_photos'").fetchone()
            if photo_table and not db().execute("SELECT 1 FROM market_photos WHERE order_id = ?", (order_id,)).fetchone():
                raise DesignError("Add a finished-product photo before marking the weaving ready.")
            db().execute("UPDATE orders SET finished_at = ? WHERE id = ?", (s.now(), order_id))
            db().execute("INSERT OR IGNORE INTO records (token, order_id, issued) VALUES (?, ?, ?)",
                         (secrets.token_urlsafe(22), order_id, s.now()))
            s.change(db(), order_id, "ready_handover", "maker", "The weaver completed the product and submitted the finishing checks.")
        else:
            s.change(db(), order_id, "quality", "maker", "Submitted for quality review.")
    elif action == "handover":
        expect(state, "ready_handover")
        if row["route"] == "pickup":
            db().execute("UPDATE orders SET pickup_code = COALESCE(pickup_code, ?) WHERE id = ?",
                         (secrets.token_hex(3).upper(), order_id))
            s.change(db(), order_id, "ready_pickup", "maker", "The finished product is ready for customer pickup.")
        else:
            carrier = request.form.get("carrier", "").strip()
            tracking = request.form.get("tracking", "").strip()
            if (not carrier or not tracking or len(carrier) > 80 or len(tracking) > 100
                    or not (carrier + tracking).isprintable()):
                raise DesignError("Enter the carrier and tracking reference from the shipment receipt.")
            db().execute("UPDATE orders SET shipment_reference=?, carrier=? WHERE id=?",
                         (tracking, carrier, order_id))
            s.change(db(), order_id, "dispatched", "maker", "The weaver recorded dispatch.")



def fulfilment_action(row, action):
    order_id, state = row["id"], row["state"]
    if action == "record_receipt":
        expect(state, "payment_pending")
        quote = s.latest_quote(db(), order_id)
        if (not row["marketplace"] or not quote or quote["id"] != row["accepted_quote"]
                or quote["revision"] != row["revision"] or request.form.get("quote") != quote["id"]
                or request.form.get("verified") != "yes"):
            abort(409)
        total = quote["item"] + quote["delivery"]
        if total <= 0 or str(total) != request.form.get("amount"):
            abort(409)
        # This records an operator's verification of a settled external payment.
        # It neither initiates a charge nor creates a transaction reference.
        db().execute("""INSERT INTO payment_receipts (order_id,quote_id,operator_id,amount,recorded)
                      VALUES (?,?,?,?,?)""", (order_id, quote["id"], g.account["id"], total, s.now()))
        db().execute("UPDATE orders SET payment_state='recorded' WHERE id=?", (order_id,))
        s.change(db(), order_id, "paid", "operator", "Operations recorded the external payment against the accepted quote.")
    elif action == "quality_pass":
        expect(state, "quality")
        if request.form.get("inspection") != "yes":
            raise DesignError("Confirm the inspection before issuing provenance.")
        db().execute("INSERT INTO records (token, order_id, issued) VALUES (?, ?, ?)",
                     (secrets.token_urlsafe(22), order_id, s.now()))
        s.change(db(), order_id, "dispatch_ready", "operator", "Inspection passed and provenance issued.")
    elif action == "rework":
        expect(state, "quality")
        s.change(db(), order_id, "weaving", "operator", note(required=True))
    elif action == "dispatch":
        expect(state, "dispatch_ready")
        s.change(db(), order_id, "dispatched", "operator", "Dispatch or pickup recorded.")
    elif action == "deliver":
        expect(state, "dispatched")
        s.change(db(), order_id, "delivered", "operator", "Delivery recorded.")
        _credit_earnings(row)
    elif action == "revoke":
        record = db().execute("SELECT * FROM records WHERE order_id = ?", (order_id,)).fetchone()
        if not record or record["revoked"]:
            abort(409)
        db().execute("UPDATE records SET revoked = ? WHERE order_id = ?", (s.now(), order_id))
        s.change(db(), order_id, state, "operator", "Public record revoked.")


@app.post("/orders/<order_id>/revise-price")
def revise_price(order_id):
    require("maker")
    with s.write(db()):
        row = scoped_order(order_id)
        offer = s.live_offer(db(), order_id, session.get("maker"))
        if not row["marketplace"] or not offer or offer["state"] != "accepted":
            abort(403)
        expect(row["state"], "checkout_ready", "payment_failed")
        quote = s.latest_quote(db(), order_id)
        if request.form.get("quote") != quote["id"] or quote["expires"] <= s.now():
            abort(409, "The offer changed or expired.")
        item = money("item")
        payout = offer["payout"] + item - quote["item"]
        if item == quote["item"] or payout <= 0:
            raise DesignError("Choose a different price that covers the costs and your work.")
        components = {key: quote[key] for key in ("materials", "packaging", "coordination_fee")}
        components["maker_payout"] = payout
        delivery = shipping_fee(row["route"], item, row["shipping_region"] or "world")
        s.issue_quote(db(), row, item, delivery, note(required=True), components, actor="maker")
        db().execute("UPDATE offers SET payout=? WHERE id=?", (payout, offer["id"]))
        s.change(db(), order_id, "checkout_ready", "maker", "Revised price sent for customer approval.")
    return redirect(url_for("order", order_id=order_id), code=303)


@app.post("/orders/<order_id>/fulfilment/<action>")
def fulfilment_issue(order_id, action):
    require("maker", "operator", "buyer")
    if action not in ("report", "resolve"):
        abort(404)
    with s.write(db()):
        row = scoped_order(order_id)
        if not row["marketplace"]:
            abort(404)
        expect(row["state"], "ready_handover", "ready_pickup", "dispatched")
        if bool(row["fulfilment_issue"]) != (action == "resolve"):
            abort(409)
        actor = session["role"]
        if action == "resolve" and actor != "operator":
            abort(403)
        detail = note(required=True)
        db().execute("UPDATE orders SET fulfilment_issue=? WHERE id=?",
                     (detail if action == "report" else None, order_id))
        s.change(db(), order_id, row["state"], actor, f"Fulfilment {action}: {detail}")
    return redirect(url_for("order", order_id=order_id), code=303)


@app.post("/orders/<order_id>/<action>")
def command(order_id, action):
    operator_actions = {"review", "changes", "quote", "quality_pass", "rework",
                        "dispatch", "deliver", "revoke", "record_receipt"}
    maker_actions = {"accept", "decline", "maker_changes", "start", "finish", "handover"}
    if action in operator_actions:
        require("operator")
    elif action in maker_actions:
        require("maker")
    elif action == "assent":
        require("buyer")
    elif action == "confirm_delivery":
        require("buyer")
    elif action == "confirm_pickup":
        require("buyer")
    elif action == "cancel":
        require("buyer", "operator")
    elif action == "retry":
        require("operator")
    else:
        abort(404)
    with s.write(db()):
        row = scoped_order(order_id)
        state = row["state"]
        if row["fulfilment_issue"] and action in {"handover", "confirm_delivery", "confirm_pickup", "deliver"}:
            abort(409, "Resolve the fulfilment issue before continuing.")
        if row["marketplace"] and action in {"deliver", "dispatch"}:
            abort(409)
        if action in {"review", "changes", "retry"}:
            review_action(row, action)
        elif action in maker_actions:
            if action == "finish" and state == "weaving" and row["marketplace"] and not marketplace_services.has_photo(db(), order_id):
                flash(tr("Add a finished piece photo before marking your work complete.", "أضيفي صورة القطعة المكتملة قبل تسجيل اكتمال عملك."))
                return redirect(url_for("order", order_id=order_id, _anchor="finish-form"), code=303)
            maker_action(row, action)
        elif action == "confirm_delivery":
            expect(state, "dispatched")
            if row["route"] == "pickup":
                abort(409, "Confirm pickup using the pickup confirmation action.")
            s.change(db(), order_id, "delivered", "buyer", "Customer confirmed delivery or pickup.")
            _credit_earnings(row)
        elif action == "confirm_pickup":
            expect(state, "ready_pickup")
            s.change(db(), order_id, "delivered", "buyer", "Customer confirmed the pickup handover.")
            _credit_earnings(row)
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
                abort(409, "Confirm the current design, quote and commission terms.")
            recipe = json.loads(s.revision(db(), row["design"], row["revision"])["recipe"])
            validate(recipe, s.workspace_rules_for(db(), row["buyer"]))
            db().execute("UPDATE orders SET accepted_quote = ? WHERE id = ?", (quote["id"], order_id))
            s.change(db(), order_id, "ready", "buyer",
                     f"Design r{row['revision']}, quote v{quote['version']} and terms {quote['policy']} accepted. No charge.")
        elif action == "cancel":
            expect(state, "payment_pending", "review", "changes", "waitlisted", "offer_open", "offer_accepted", "quote_issued", "ready", "checkout_ready", "payment_failed")
            db().execute("UPDATE offers SET state = 'released' WHERE order_id = ? AND state IN ('open', 'accepted')",
                         (order_id,))
            if state == "payment_pending":
                db().execute("UPDATE orders SET payment_state=NULL WHERE id=?", (order_id,))
            s.change(db(), order_id, "canceled", session.get("role", "buyer"))
        else:
            fulfilment_action(row, action)
    if action in {"decline", "maker_changes"}:
        return redirect(url_for("seller"))
    return redirect(url_for("order", order_id=order_id))


@app.post("/orders/<order_id>/checkout")
def checkout(order_id):
    require("buyer")
    payload = request.get_json(silent=True) or request.form
    if not hasattr(payload, "get"):
        abort(400)
    is_json = request.is_json
    if "payment_result" in payload:
        abort(400)
    with s.write(db()):
        row = scoped_order(order_id)
        if not row["marketplace"]:
            abort(404)
        if row["accepted_quote"] and row["state"] not in ("canceled", "payment_pending"):
            if is_json:
                return {"state": row["state"], "url": url_for("order", order_id=order_id)}
            return redirect(url_for("order", order_id=order_id))
        expect(row["state"], "checkout_ready", "payment_failed", "payment_pending")
        locked = row["state"] == "payment_pending"
        route, address, region = row["route"], row["delivery_address"], row["shipping_region"]
        if not locked and any(key in payload for key in ("address", "route", "shipping_region")):
            route, address, region = parse_delivery(dict(payload))
        if route != "pickup" and not address:
            raise DesignError("Enter a delivery address.")
        quote = s.latest_quote(db(), order_id)
        # Already accepted terms remain locked, even after the quote window.
        if not quote or quote["revision"] != row["revision"] or (locked and row["accepted_quote"] != quote["id"]):
            abort(409)
        if not locked and quote["expires"] <= s.now():
            db().execute("UPDATE offers SET state='released' WHERE order_id=? AND state='accepted'", (order_id,))
            s.change(db(), order_id, "waitlisted", "system", "The accepted price expired before checkout; a new match is needed.")
            if is_json:
                return {"state": "expired", "url": url_for("order", order_id=order_id)}
            flash(tr("The checkout window expired. We will find another available weaver.",
                     "انتهت مهلة إتمام الطلب. سنبحث عن حرفية متاحة أخرى."))
            return redirect(url_for("order", order_id=order_id))
        # A stale checkout must not replace the current delivery snapshot.
        approved_total = payload.get("approved_total")
        amount = quote["item"] + quote["delivery"]
        current = (payload.get("quote") == quote["id"] and not isinstance(approved_total, bool)
                   and str(approved_total) == str(amount))
        if current and not locked and ("address" in payload or route != row["route"]):
            delivery_fee = (quote["delivery"] if (route, region) == (row["route"], row["shipping_region"])
                            else shipping_fee(route, quote["item"], region))
            save_snapshot(order_id, route, payload)
            db().execute("UPDATE orders SET route=?, delivery_address=?, shipping_region=? WHERE id=?",
                         (route, address or None, region, order_id))
            if quote["delivery"] != delivery_fee:
                components = {key: quote[key] for key in ("maker_payout", "materials", "packaging", "coordination_fee")}
                s.issue_quote(db(), row, quote["item"], delivery_fee, quote["note"], components, actor="system")
                s.change(db(), order_id, "checkout_ready", "system", "Delivery choice updated. Review the new total.")
                quote = s.latest_quote(db(), order_id)
                current = False
        if not current:
            if is_json:
                return {"state": "approval_required", "quote": quote["id"], "total": quote["item"] + quote["delivery"],
                        "item": quote["item"], "delivery": quote["delivery"]}
            flash(tr("Review the current quote and total before accepting.",
                     "راجع عرض السعر والإجمالي الحالي قبل الموافقة."))
            return redirect(url_for("order", order_id=order_id))
        db().execute("""UPDATE orders SET accepted_quote=?, payment_state='not_collected',
                      payment_reference=NULL WHERE id=?""", (quote["id"], order_id))
        s.change(db(), order_id, "ready", "buyer", "Checkout completed. No funds collected.")
        response = {"state": "ready", "total": amount, "url": url_for("order", order_id=order_id)}
    if is_json:
        return response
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
        orders.revision, orders.finished_at, CASE WHEN orders.attribution = 1 THEN makers.name END AS name,
        revisions.recipe FROM records JOIN orders ON orders.id = records.order_id
        JOIN revisions ON revisions.design = orders.design AND revisions.version = orders.revision
        JOIN offers ON offers.order_id = orders.id AND offers.state IN ('accepted', 'complete')
        JOIN makers ON makers.id = offers.maker WHERE token = ?""", (token,)).fetchone()
    if not record:
        abort(404)
    public = dict(record)
    recipe = json.loads(public["recipe"])
    recipe["inscription"] = ""
    recipe.pop("inscription_band", None)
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
                           product=product_for(public_recipe), recipe=public_recipe), 410 if record["revoked"] else 200


@app.get("/verify/<token>/qr")
def qr(token):
    if public_record(token)["revoked"]:
        abort(410)
    buf = io.BytesIO()
    origin = public_origin
    path = url_for("verify", token=token, _external=not origin)
    image = qrcode.make(f"{origin}{path}", image_factory=SvgPathImage)
    image.save(buf)
    buf.seek(0)
    return send_file(buf, mimetype="image/svg+xml")


import marketplace_services

with app.app_context():
    marketplace_services.initialize(db())
marketplace_services.register(app, db, scoped_order)

init_addresses(app, db)
