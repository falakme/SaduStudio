"""Private marketplace conversations, activity, and finished-textile photos."""

from io import BytesIO

from flask import Blueprint, abort, flash, g, redirect, render_template, request, send_file, session, url_for
from PIL import Image, ImageOps, UnidentifiedImageError

import store


SCHEMA = """
CREATE TABLE IF NOT EXISTS market_messages (
    id INTEGER PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(id),
    maker TEXT NOT NULL,
    sender TEXT NOT NULL REFERENCES accounts(id),
    role TEXT NOT NULL CHECK (role IN ('buyer', 'maker', 'operator')),
    body TEXT NOT NULL,
    created INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS market_messages_thread ON market_messages(order_id, maker, id);
CREATE TABLE IF NOT EXISTS market_activity_read (
    account TEXT NOT NULL REFERENCES accounts(id),
    kind TEXT NOT NULL,
    item INTEGER NOT NULL,
    PRIMARY KEY (account, kind, item)
);
CREATE TABLE IF NOT EXISTS market_photos (
    order_id TEXT PRIMARY KEY REFERENCES orders(id),
    content BLOB NOT NULL,
    mime TEXT NOT NULL,
    uploaded INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS market_cases (
    id INTEGER PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(id),
    reporter TEXT NOT NULL REFERENCES accounts(id),
    description TEXT NOT NULL,
    created INTEGER NOT NULL,
    resolved INTEGER
);
CREATE TABLE IF NOT EXISTS market_reviews (
    order_id TEXT PRIMARY KEY REFERENCES orders(id),
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL,
    created INTEGER NOT NULL
);
"""

ACTIVITY = {
    "offer_open": ("A weaver can review this design", "التصميم جاهز لمراجعة الحرفية"),
    "checkout_ready": ("Your design is ready to order", "تصميمك جاهز للطلب"),
    "paid": ("Purchase confirmed", "تم تأكيد الشراء"),
    "weaving": ("Weaving started", "بدأ النسج"),
    "ready_handover": ("Textile ready", "قطعتك جاهزة"),
    "dispatched": ("Textile on its way", "القطعة في الطريق"),
    "ready_pickup": ("Ready for pickup", "جاهز للاستلام"),
    "delivered": ("Order complete", "اكتمل الطلب"),
}


def initialize(connection):
    connection.executescript(SCHEMA)


def has_photo(connection, order_id):
    return connection.execute("SELECT 1 FROM market_photos WHERE order_id = ?", (order_id,)).fetchone() is not None


def normalized_photo(upload):
    if not upload:
        abort(400, "Choose a finished-product photograph.")
    raw = upload.stream.read(4 * 1024 * 1024 + 1)
    if len(raw) > 4 * 1024 * 1024:
        abort(413, "Choose a photograph smaller than 4 MB.")
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 18_000_000 or getattr(image, "is_animated", False):
                abort(400, "Choose a still photograph under 18 megapixels.")
            image.thumbnail((1600, 1600))
            normalized = ImageOps.exif_transpose(image).convert("RGB")
            output = BytesIO()
            normalized.save(output, format="JPEG", quality=88, optimize=True)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        abort(400, "Choose a readable JPEG, PNG, or WebP photograph.")


def register(app, db, scoped_order):
    market = Blueprint("market", __name__)

    @market.before_request
    def require_account():
        if not g.get("account"):
            if request.method != "GET":
                abort(403)
            return redirect(url_for("sign_in", next=request.path))

    def active_participants(order_id):
        row = scoped_order(order_id)
        offer = store.live_offer(db(), order_id)
        if not offer or not db().execute("SELECT 1 FROM accounts WHERE id = ?", (offer["maker"],)).fetchone():
            abort(404)
        return row, offer

    def visible_orders():
        role = session.get("role", "buyer")
        key = g.account["id"]
        if role == "maker":
            return db().execute("""SELECT o.id, o.state, o.created FROM orders o JOIN offers f ON f.order_id=o.id
                WHERE f.maker=? AND f.state IN ('open','accepted','complete') ORDER BY o.created DESC""", (key,)).fetchall()
        return db().execute("SELECT id, state, created FROM orders WHERE buyer=? ORDER BY created DESC", (key,)).fetchall()

    @market.get("/messages")
    def inbox():
        rows = visible_orders()
        threads = []
        for row in rows:
            offer = store.live_offer(db(), row["id"])
            if not offer or not db().execute("SELECT 1 FROM accounts WHERE id=?", (offer["maker"],)).fetchone():
                continue
            latest = db().execute("""SELECT m.*, r.item IS NULL AND m.sender != ? AS unread FROM market_messages m
                LEFT JOIN market_activity_read r ON r.account=? AND r.kind='message' AND r.item=m.id
                WHERE m.order_id=? AND m.maker=? ORDER BY m.id DESC LIMIT 1""",
                (g.account["id"], g.account["id"], row["id"], offer["maker"])).fetchone()
            threads.append((row, latest))
        return render_template("market_activity.html", page="messages", threads=threads)

    @market.route("/orders/<order_id>/messages", methods=["GET", "POST"])
    def thread(order_id):
        connection = db()
        if request.method == "POST":
            body = request.form.get("message", "").strip()
            if not 1 <= len(body) <= 1500 or "\x00" in body:
                abort(400, "Write a message between 1 and 1,500 characters.")
            with store.write(connection):
                _, offer = active_participants(order_id)
                connection.execute("""INSERT INTO market_messages (order_id,maker,sender,role,body,created)
                    VALUES (?,?,?,?,?,?)""", (order_id, offer["maker"], g.account["id"],
                    session.get("role", "buyer"), body, store.now()))
            return redirect(url_for("market.thread", order_id=order_id), code=303)
        row, offer = active_participants(order_id)
        messages = connection.execute("""SELECT * FROM market_messages WHERE order_id=? AND maker=? ORDER BY id""",
                                      (order_id, offer["maker"])).fetchall()
        return render_template("market_activity.html", page="thread", row=row, messages=messages,
                               activity=ACTIVITY)

    @market.get("/notifications")
    def notifications():
        connection = db()
        seen = {(row["kind"], row["item"]) for row in connection.execute(
            "SELECT kind,item FROM market_activity_read WHERE account=?", (g.account["id"],))}
        entries = []
        for row in visible_orders():
            order_id = row["id"]
            for event in connection.execute("SELECT id, state, at FROM events WHERE order_id=? ORDER BY id DESC LIMIT 20", (order_id,)):
                if event["state"] in ACTIVITY:
                    entries.append(("event", event["id"], order_id, event["at"], ACTIVITY[event["state"]]))
            offer = store.live_offer(connection, order_id)
            if not offer:
                continue
            for message in connection.execute("""SELECT id, created FROM market_messages
                WHERE order_id=? AND maker=? AND sender!=? ORDER BY id DESC LIMIT 20""",
                (order_id, offer["maker"], g.account["id"])):
                entries.append(("message", message["id"], order_id, message["created"], ("New message", "رسالة جديدة")))
        entries.sort(key=lambda entry: (entry[3], entry[1]), reverse=True)
        return render_template("market_activity.html", page="notifications", entries=entries[:100], seen=seen)

    @market.post("/notifications/read")
    def read_activity():
        order_id = request.form.get("order", "")
        kind = request.form.get("kind")
        item = request.form.get("item", type=int)
        if kind not in {"message", "event"} or item is None:
            abort(400)
        connection = db()
        with store.write(connection):
            scoped_order(order_id)
            if kind == "message":
                _, offer = active_participants(order_id)
                valid = connection.execute("SELECT 1 FROM market_messages WHERE id=? AND order_id=? AND maker=?",
                                           (item, order_id, offer["maker"])).fetchone()
            else:
                valid = connection.execute("SELECT 1 FROM events WHERE id=? AND order_id=?", (item, order_id)).fetchone()
            if not valid:
                abort(404)
            connection.execute("INSERT OR IGNORE INTO market_activity_read VALUES (?,?,?)", (g.account["id"], kind, item))
        return redirect(url_for("market.thread" if kind == "message" else "order", order_id=order_id), code=303)

    @market.get("/orders/<order_id>/photo/edit")
    def photo_form(order_id):
        if g.account_role != "maker":
            abort(403)
        row = scoped_order(order_id)
        if row["state"] != "weaving":
            abort(409, "You can add the photograph while weaving.")
        return render_template("market_activity.html", page="photo", row=row,
                               saved_photo=has_photo(db(), order_id))

    @market.route("/orders/<order_id>/photo", methods=["GET", "POST"])
    def photo(order_id):
        connection = db()
        if request.method == "POST":
            if g.account_role != "maker":
                abort(403)
            scoped_order(order_id)
            contents = normalized_photo(request.files.get("photo"))
            with store.write(connection):
                row = scoped_order(order_id)
                if row["state"] != "weaving":
                    abort(409, "Upload the photograph before marking the textile ready.")
                connection.execute("""INSERT INTO market_photos VALUES (?, ?, 'image/jpeg', ?)
                    ON CONFLICT(order_id) DO UPDATE SET content=excluded.content, uploaded=excluded.uploaded""",
                    (order_id, contents, store.now()))
            return redirect(url_for("order", order_id=order_id), code=303)
        scoped_order(order_id)
        saved = connection.execute("SELECT content, mime FROM market_photos WHERE order_id=?", (order_id,)).fetchone()
        if not saved:
            abort(404)
        return send_file(BytesIO(saved["content"]), mimetype=saved["mime"], max_age=0)

    @market.route("/orders/<order_id>/support", methods=["GET", "POST"])
    def support(order_id):
        row = scoped_order(order_id)
        connection = db()
        if request.method == "POST":
            description = request.form.get("description", "").strip()
            if not 1 <= len(description) <= 1000:
                abort(400, "Describe the issue in 1,000 characters or fewer.")
            with store.write(connection):
                scoped_order(order_id)
                connection.execute("""INSERT INTO market_cases (order_id,reporter,description,created)
                    VALUES (?,?,?,?)""", (order_id, g.account["id"], description, store.now()))
            return redirect(url_for("market.support", order_id=order_id), code=303)
        cases = connection.execute("""SELECT * FROM market_cases WHERE order_id=? AND reporter=?
            ORDER BY id DESC""", (order_id, g.account["id"])).fetchall()
        return render_template("market_activity.html", page="support", row=row, cases=cases)

    @market.get("/operator/support")
    def support_queue():
        if g.account_role != "operator" or session.get("role") != "operator":
            abort(403)
        cases = db().execute("SELECT * FROM market_cases ORDER BY resolved IS NOT NULL, id DESC LIMIT 100").fetchall()
        return render_template("market_activity.html", page="support-queue", cases=cases)

    @market.post("/operator/support/<int:case_id>/resolve")
    def resolve_case(case_id):
        if g.account_role != "operator" or session.get("role") != "operator":
            abort(403)
        with store.write(db()):
            db().execute("UPDATE market_cases SET resolved=? WHERE id=? AND resolved IS NULL", (store.now(), case_id))
        return redirect(url_for("market.support_queue"), code=303)

    @market.post("/orders/<order_id>/rating")
    def review(order_id):
        if session.get("role") != "buyer":
            abort(403)
        rating = request.form.get("rating", type=int)
        comment = request.form.get("comment", "").strip()
        if rating not in range(1, 6) or len(comment) > 1000:
            abort(400, "Choose a rating from one to five and keep the comment under 1,000 characters.")
        with store.write(db()):
            row = scoped_order(order_id)
            if row["state"] != "delivered":
                abort(409)
            db().execute("""INSERT INTO market_reviews VALUES (?,?,?,?)
                ON CONFLICT(order_id) DO UPDATE SET rating=excluded.rating, comment=excluded.comment""",
                (order_id, rating, comment, store.now()))
        flash("Review saved." if session.get("locale") != "ar" else "تم حفظ تقييمك.")
        return redirect(url_for("order", order_id=order_id), code=303)

    app.register_blueprint(market)
