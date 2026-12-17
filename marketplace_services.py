"""Private marketplace conversations, activity, and finished-textile photos."""

from io import BytesIO
import json
import time

from flask import Blueprint, Response, abort, flash, g, redirect, render_template, request, send_file, session, stream_with_context, url_for
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.exceptions import HTTPException

import inspection
import store
from design import MOTIFS, PRODUCTS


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
CREATE INDEX IF NOT EXISTS orders_by_buyer_state ON orders(buyer,state);
CREATE INDEX IF NOT EXISTS events_by_order_state ON events(order_id, state, id);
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
CREATE TABLE IF NOT EXISTS market_case_messages (
    id INTEGER PRIMARY KEY,
    case_id INTEGER NOT NULL REFERENCES market_cases(id),
    sender TEXT NOT NULL REFERENCES accounts(id),
    body TEXT NOT NULL,
    created INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS market_case_messages_thread ON market_case_messages(case_id, id);
CREATE TABLE IF NOT EXISTS market_reviews (
    order_id TEXT PRIMARY KEY REFERENCES orders(id),
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL,
    created INTEGER NOT NULL
);
"""

ACTIVITY = {
    "offer_open": ("Finding a weaver", "جارٍ البحث عن حرفية"),
    "waitlisted": ("Finding a weaver", "جارٍ البحث عن حرفية"),
    "changes": ("Design changes requested", "طُلب تعديل التصميم"),
    "canceled": ("Request cancelled", "أُلغي الطلب"),
    "payment_failed": ("Payment incomplete", "لم يكتمل الدفع"),
    "checkout_ready": ("Weaver accepted · Review quote", "وافقت الحرفية · راجع العرض"),
    "payment_pending": ("Checkout", "الدفع"),
    "ready": ("Ready to weave", "جاهز للنسج"),
    "paid": ("Order confirmed", "تم تأكيد الطلب"),
    "weaving": ("Weaving started", "بدأ النسج"),
    "ready_handover": ("Textile ready", "قطعتك جاهزة"),
    "dispatched": ("Textile on its way", "القطعة في الطريق"),
    "ready_pickup": ("Ready for pickup", "جاهز للاستلام"),
    "delivered": ("Order complete", "اكتمل الطلب"),
}


def initialize(connection):
    connection.executescript(SCHEMA + inspection.SCHEMA)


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

    def render_summary(template, **context):
        # Only use IDs from scoped view results. A former maker may still
        # have a support ticket after their access to the order has ended.
        ids = {thread[0]["id"] for thread in context.get("threads", ())}
        ids.update(entry[2] for entry in context.get("entries", ()))
        if "row" in context:
            ids.add(context["row"]["id"])
        cases = context.get("cases", context.get("support_cases", ()))
        case_ids = {case["order_id"] for case in cases}
        if "case" in context:
            case_ids.add(context["case"]["order_id"])
        if case_ids and session.get("role") != "operator":
            case_ids.intersection_update(row["id"] for row in visible_orders())
        return render_template(template, textiles=store.order_recipes(db(), ids | case_ids), **context)

    @market.before_request
    def require_account():
        if not g.get("account"):
            if request.method != "GET":
                abort(403)
            return redirect(url_for("sign_in", next=request.path))

    def active_participants(order_id, maker_id=None):
        row = scoped_order(order_id)
        if session.get("role") == "maker":
            maker_id = session.get("maker")
        offer = store.live_offer(db(), order_id, maker_id)
        if not offer or offer["state"] not in ("accepted", "complete") or not db().execute("SELECT 1 FROM accounts WHERE id = ?", (offer["maker"],)).fetchone():
            abort(404)
        return row, offer

    def visible_orders():
        role = session.get("role", "buyer")
        key = g.account["id"]
        if role == "maker":
            return db().execute("""SELECT o.id FROM orders o JOIN offers f ON f.order_id=o.id
                WHERE f.maker=? AND f.state IN ('open','accepted','complete') ORDER BY o.created DESC""", (key,)).fetchall()
        return db().execute("SELECT id FROM orders WHERE buyer=? ORDER BY created DESC", (key,)).fetchall()

    def conversation_name(row, offer):
        other_id = row["buyer"] if session.get("role") == "maker" else offer["maker"]
        other = db().execute("SELECT name FROM accounts WHERE id = ?", (other_id,)).fetchone()
        fallback = ("Customer", "العميل") if session.get("role") == "maker" else ("Weaver", "الحرفية")
        return (other["name"] if other and other["name"] else (fallback[1] if session.get("locale") == "ar" else fallback[0]))

    def message_threads():
        maker = session.get("role") == "maker"
        rows = db().execute("""
            SELECT o.id, f.maker, a.name, m.body, m.created, m.sender!=:account AND r.item IS NULL AS unread
            FROM offers f JOIN orders o ON o.id=f.order_id
            JOIN accounts a ON a.id=CASE WHEN :maker THEN o.buyer ELSE f.maker END
            LEFT JOIN market_messages m ON m.id=(
                SELECT MAX(id) FROM market_messages WHERE order_id=o.id AND maker=f.maker)
            LEFT JOIN market_activity_read r ON r.account=:account AND r.kind='message' AND r.item=m.id
            WHERE f.state IN ('accepted','complete')
              AND ((:maker=1 AND f.maker=:account) OR (:maker=0 AND o.buyer=:account))
            ORDER BY COALESCE(m.created,o.created) DESC, m.id DESC, o.created DESC
        """, {"account": g.account["id"], "maker": maker})
        fallback = ("Customer", "العميل") if maker else ("Weaver", "الحرفية")
        return [(row, row if row["body"] else None, row["name"] or fallback[session.get("locale") == "ar"],
                 row["maker"]) for row in rows]

    def support_cases():
        account_id = g.account["id"]
        return db().execute("""SELECT c.*, EXISTS(
            SELECT 1 FROM market_case_messages m LEFT JOIN market_activity_read r
            ON r.account=? AND r.kind='support-message' AND r.item=m.id
            WHERE m.case_id=c.id AND m.sender!=? AND r.item IS NULL
        ) AS unread FROM market_cases c WHERE c.reporter=? ORDER BY c.id DESC""",
                            (account_id, account_id, account_id)).fetchall()

    @market.get("/messages")
    def inbox():
        return render_summary("messages.html", page="messages", threads=message_threads(), support_cases=support_cases())

    def has_unread_messages():
        account_id = g.account["id"]
        role = session.get("role", "buyer")
        if role == "operator" and g.account_role == "operator":
            return bool(db().execute("""SELECT EXISTS(
                SELECT 1 FROM market_cases c LEFT JOIN market_activity_read r
                    ON r.account=? AND r.kind='support-case' AND r.item=c.id
                WHERE r.item IS NULL UNION ALL
                SELECT 1 FROM market_case_messages m LEFT JOIN market_activity_read r
                    ON r.account=? AND r.kind='support-message' AND r.item=m.id
                WHERE m.sender != ? AND r.item IS NULL
            )""", (account_id, account_id, account_id)).fetchone()[0])
        if role not in {"buyer", "maker"}:
            return False
        weaver_unread = bool(db().execute("""SELECT EXISTS(
            SELECT 1 FROM market_messages m
            JOIN orders o ON o.id=m.order_id
            JOIN offers f ON f.order_id=m.order_id AND f.maker=m.maker
            LEFT JOIN market_activity_read r ON r.account=? AND r.kind='message' AND r.item=m.id
            WHERE m.sender != ? AND r.item IS NULL AND f.state IN ('accepted','complete')
              AND ((?='buyer' AND o.buyer=?) OR (?='maker' AND f.maker=?))
        )""", (account_id, account_id, role, account_id, role, account_id)).fetchone()[0])
        support_unread = bool(db().execute("""SELECT EXISTS(
            SELECT 1 FROM market_case_messages m JOIN market_cases c ON c.id=m.case_id
            LEFT JOIN market_activity_read r ON r.account=? AND r.kind='support-message' AND r.item=m.id
            WHERE c.reporter=? AND m.sender != ? AND r.item IS NULL
        )""", (account_id, account_id, account_id)).fetchone()[0])
        return weaver_unread or support_unread

    def action_waiting():
        # Highlight an actionable change, not every passive status in history.
        role = session.get("role")
        if role not in ("buyer", "maker"):
            return False
        scope = """o.buyer=:account AND o.state IN
            ('checkout_ready','changes','dispatched','ready_pickup')""" if role == "buyer" else """
            o.state IN ('offer_open','paid','ready') AND EXISTS (
                SELECT 1 FROM offers f WHERE f.order_id=o.id AND f.maker=:account
                AND (f.state='open' OR (f.state='accepted' AND (o.state='ready' OR o.payment_state='recorded'))))"""
        return bool(db().execute(f"""SELECT EXISTS(
            SELECT 1 FROM orders o WHERE {scope}
            AND (SELECT MAX(e.id) FROM events e WHERE e.order_id=o.id AND e.state=o.state)
              NOT IN (SELECT item FROM market_activity_read WHERE account=:account AND kind='event')
        )""", {"account": g.account["id"]}).fetchone()[0])

    @market.get("/messages/unread")
    def unread_messages():
        return {"unread": has_unread_messages(), "action": action_waiting()}

    @market.get("/messages/unread/events")
    def unread_events():
        account_id = g.account["id"]
        account_role = g.account_role

        @stream_with_context
        def events():
            last = None
            last_action = None
            yield "retry: 1000\n\n"
            for tick in range(50):
                account = db().execute("SELECT email, role FROM accounts WHERE id=?", (account_id,)).fetchone()
                if not account or account["email"] == f"deleted-{account_id}@invalid.local" or account["role"] != account_role:
                    yield "event: closed\ndata: access changed\n\n"
                    return
                unread = has_unread_messages()
                if unread != last:
                    last = unread
                    yield f"event: unread\ndata: {int(unread)}\n\n"
                elif tick % 10 == 0:
                    yield ": heartbeat\n\n"
                if tick % 8 == 0:
                    action = action_waiting()
                    if action != last_action:
                        last_action = action
                        yield f"event: action\ndata: {int(action)}\n\n"
                time.sleep(.5)

        return Response(events(), mimetype="text/event-stream", headers={
            "Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})

    @market.get("/orders/<order_id>/messages/events")
    def message_events(order_id):
        _, offer = active_participants(order_id, request.args.get("maker"))
        maker_id = offer["maker"]
        account_id = g.account["id"]
        account_role = g.account_role
        cursor = request.args.get("after", "0")
        if not cursor.isdecimal() or len(cursor) > 18:
            abort(400)
        last_id = int(cursor)

        @stream_with_context
        def events():
            nonlocal last_id
            yield "retry: 1000\n\n"
            for tick in range(50):
                account = db().execute("SELECT email, role FROM accounts WHERE id=?", (account_id,)).fetchone()
                if not account or account["email"] == f"deleted-{account_id}@invalid.local" or account["role"] != account_role:
                    yield "event: closed\ndata: access changed\n\n"
                    return
                try:
                    active_participants(order_id, maker_id)
                except HTTPException:
                    yield "event: closed\ndata: access changed\n\n"
                    return
                latest = db().execute("SELECT COALESCE(MAX(id), 0) FROM market_messages WHERE order_id=? AND maker=?",
                                      (order_id, maker_id)).fetchone()[0]
                if latest > last_id:
                    last_id = latest
                    yield f"event: message-update\ndata: {last_id}\n\n"
                elif tick % 10 == 0:
                    yield ": heartbeat\n\n"
                time.sleep(.5)

        return Response(events(), mimetype="text/event-stream", headers={
            "Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})

    @market.route("/orders/<order_id>/messages", methods=["GET", "POST"])
    def thread(order_id):
        connection = db()
        requested_maker = request.values.get("maker")
        if request.method == "POST":
            body = request.form.get("message", "").strip()
            if not 1 <= len(body) <= 1500 or "\x00" in body:
                abort(400, "Write a message between 1 and 1,500 characters.")
            with store.write(connection):
                _, offer = active_participants(order_id, requested_maker)
                connection.execute("""INSERT INTO market_messages (order_id,maker,sender,role,body,created)
                    VALUES (?,?,?,?,?,?)""", (order_id, offer["maker"], g.account["id"],
                    session.get("role", "buyer"), body, store.now()))
            return redirect(url_for("market.thread", order_id=order_id, maker=offer["maker"]), code=303)
        row, offer = active_participants(order_id, requested_maker)
        messages = connection.execute("""SELECT * FROM market_messages WHERE order_id=? AND maker=? ORDER BY id""",
                                      (order_id, offer["maker"])).fetchall()
        with store.write(connection):
            connection.executemany("INSERT OR IGNORE INTO market_activity_read (account, kind, item) VALUES (?, 'message', ?)",
                                   [(g.account["id"], message["id"]) for message in messages if message["sender"] != g.account["id"]])
        return render_summary("messages.html", page="thread", row=row, messages=messages,
                               threads=message_threads(), other_name=conversation_name(row, offer),
                               quote=store.latest_quote(connection, order_id) if session.get("role", "buyer") == "buyer" else None,
                               payout=offer["payout"] if session.get("role") == "maker" else None,
                               thread_maker=offer["maker"], support_cases=support_cases(), activity=ACTIVITY)

    @market.get("/notifications")
    def notifications():
        # Bound the feed before fetching any recipes. One current status per
        # order and one incoming-message summary per visible conversation.
        maker = session.get("role") == "maker"
        rows = db().execute("""
            WITH visible AS (
                SELECT o.id, o.state, o.fulfilment_issue, o.marketplace, o.payment_state FROM orders o
                WHERE (:maker=0 AND o.buyer=:account) OR (:maker=1 AND EXISTS (
                    SELECT 1 FROM offers f WHERE f.order_id=o.id AND f.maker=:account
                    AND f.state IN ('open','accepted','complete')))
            )
            SELECT 'event' AS kind, e.id AS item, o.id AS order_id, e.at AS stamp,
                   CASE WHEN o.marketplace AND o.state='paid' AND o.payment_state IS NOT 'recorded'
                        THEN 'payment_pending' ELSE o.state END AS state,
                   o.fulfilment_issue, r.item IS NULL AS unread
            FROM visible o JOIN events e ON e.id=(
                SELECT MAX(id) FROM events WHERE order_id=o.id AND state=o.state)
            LEFT JOIN market_activity_read r ON r.account=:account AND r.kind='event' AND r.item=e.id
            UNION ALL
            SELECT 'message', MAX(m.id), m.order_id, MAX(m.created), NULL, NULL,
                   COUNT(*) FILTER (WHERE r.item IS NULL)
            FROM visible o JOIN market_messages m ON m.order_id=o.id
            LEFT JOIN market_activity_read r ON r.account=:account AND r.kind='message' AND r.item=m.id
            WHERE m.sender!=:account AND (:maker=0 OR m.maker=:account)
              AND EXISTS (SELECT 1 FROM offers f WHERE f.order_id=m.order_id AND f.maker=m.maker
                          AND f.state IN ('accepted','complete'))
            GROUP BY m.order_id, m.maker
            ORDER BY stamp DESC, item DESC LIMIT 100
        """, {"account": g.account["id"], "maker": maker})
        entries = []
        for row in rows:
            label = ACTIVITY.get(row["state"])
            if row["kind"] == "message":
                label = ("New message", "رسالة جديدة") if row["unread"] else ("Conversation", "المحادثة")
            elif row["fulfilment_issue"]:
                label = ("Handover on hold", "التسليم معلّق")
            elif maker and row["state"] == "offer_open":
                label = ("New weaving request", "طلب نسج جديد")
            elif maker and row["state"] == "checkout_ready":
                label = ("Waiting for customer approval", "بانتظار موافقة العميل")
            if label:
                entries.append((row["kind"], row["item"], row["order_id"], row["stamp"], label, row["unread"]))
        return render_summary("market_activity.html", page="notifications", entries=entries)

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
                message = connection.execute("SELECT maker FROM market_messages WHERE id=? AND order_id=?",
                                             (item, order_id)).fetchone()
                if not message:
                    abort(404)
                _, offer = active_participants(order_id, message["maker"])
                valid = offer["maker"] == message["maker"]
            else:
                valid = connection.execute("SELECT 1 FROM events WHERE id=? AND order_id=?", (item, order_id)).fetchone()
            if not valid:
                abort(404)
            connection.execute("INSERT OR IGNORE INTO market_activity_read VALUES (?,?,?)", (g.account["id"], kind, item))
        if kind == "message":
            return redirect(url_for("market.thread", order_id=order_id, maker=message["maker"]), code=303)
        return redirect(url_for("order", order_id=order_id), code=303)

    @market.post("/maker/preferences")
    def preferences():
        if g.account_role != "maker":
            abort(403)
        products = set(request.form.getlist("products"))
        skills = set(request.form.getlist("skills"))
        if (not products or not products.issubset(PRODUCTS)
                or not skills.intersection(MOTIFS) or not skills.issubset({*MOTIFS, "woven_text"})):
            flash("اختاري قطعة وزخرفة على الأقل." if session.get("locale") == "ar"
                  else "Choose at least one product and one motif.")
            return redirect(url_for("seller", _anchor="craft-preferences"), code=303)
        values = sorted(skills) + ["product:" + key for key in sorted(products)]
        with store.write(db()):
            db().execute("UPDATE makers SET skills=? WHERE id=?", (",".join(values), g.account["id"]))
            store.match_pending(db())
        flash("تم حفظ اختيارات العمل." if session.get("locale") == "ar" else "Work preferences saved.")
        return redirect(url_for("seller"), code=303)

    def approved_design(row):
        return json.loads(store.revision(db(), row["design"], row["revision"])["recipe"])

    def photo_page(row, error=None):
        return render_summary("market_activity.html", page="photo", row=row, photo_error=error,
                               inspection_recipe=approved_design(row) if inspection.enabled() else None,
                               saved_photo=has_photo(db(), row["id"]))

    @market.get("/orders/<order_id>/inspection")
    def inspection_panel(order_id):
        if g.account_role != "maker":
            abort(403)
        row, _ = active_participants(order_id)
        report = inspection.report_for(db(), row)
        if not report:
            abort(404)
        return render_template("inspection.html", row=row, inspection=report)

    @market.post("/orders/<order_id>/inspection/retry")
    def retry_inspection(order_id):
        if g.account_role != "maker":
            abort(403)
        connection = db()
        with store.write(connection):
            row, _ = active_participants(order_id)
            if row["state"] != "weaving":
                abort(409)
            report = inspection.report_for(connection, row)
            if not report or report["digest"] != request.form.get("photo_version"):
                abort(409)
            if report["status"] == "unavailable" and inspection.enabled():
                photo = connection.execute("SELECT content FROM market_photos WHERE order_id=?",
                                           (order_id,)).fetchone()["content"]
                job = inspection.schedule(connection, row, photo)
            else:
                job = None
        if job:
            inspection.start(app, db, order_id, job, approved_design(row), photo, None)
        return redirect(url_for("order", order_id=order_id, _anchor="textile-inspection"), code=303)

    @market.get("/orders/<order_id>/photo/edit")
    def photo_form(order_id):
        if g.account_role != "maker":
            abort(403)
        row, _ = active_participants(order_id)
        if row["state"] != "weaving":
            abort(409, "You can add the photograph while weaving.")
        return photo_page(row)

    @market.route("/orders/<order_id>/photo", methods=["GET", "POST"])
    def photo(order_id):
        connection = db()
        if request.method == "POST":
            if g.account_role != "maker":
                abort(403)
            row, _ = active_participants(order_id)
            if row["state"] != "weaving":
                abort(409, "Upload the photograph before marking the textile ready.")
            try:
                contents = normalized_photo(request.files.get("photo"))
            except HTTPException as error:
                if error.code not in (400, 413):
                    raise
                from locales import translate_error
                return photo_page(row, translate_error(error.description, session.get("locale", "en"), error.code)), error.code
            reference = None
            manual = request.form.get("manual_only") == "yes"
            if not manual and inspection.enabled() and request.files.get("design_preview"):
                try:
                    reference = normalized_photo(request.files["design_preview"])
                except HTTPException:
                    pass  # The server's locked specification is sufficient without a rendering.
            with store.write(connection):
                row, _ = active_participants(order_id)
                if row["state"] != "weaving":
                    abort(409, "Upload the photograph before marking the textile ready.")
                connection.execute("""INSERT INTO market_photos VALUES (?, ?, 'image/jpeg', ?)
                    ON CONFLICT(order_id) DO UPDATE SET content=excluded.content, uploaded=excluded.uploaded""",
                    (order_id, contents, store.now()))
                job = inspection.schedule(connection, row, contents, manual=manual)
            if job:
                inspection.start(app, db, order_id, job, approved_design(row), contents, reference)
            return redirect(url_for("order", order_id=order_id, _anchor="textile-inspection"), code=303)
        row = scoped_order(order_id)
        # Draft photographs are private even if the customer knows the endpoint.
        if row["state"] not in {"ready_handover", "ready_pickup", "dispatched", "delivered"}:
            if g.account_role != "maker":
                abort(404)
            active_participants(order_id)
        saved = connection.execute("SELECT content, mime FROM market_photos WHERE order_id=?", (order_id,)).fetchone()
        if not saved:
            abort(404)
        response = send_file(BytesIO(saved["content"]), mimetype=saved["mime"], max_age=0)
        response.headers["Cache-Control"] = "private, no-store"
        return response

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
                case_id = connection.execute("""INSERT INTO market_cases (order_id,reporter,description,created)
                    VALUES (?,?,?,?)""", (order_id, g.account["id"], description, store.now())).lastrowid
            return redirect(url_for("market.support_thread", case_id=case_id), code=303)
        cases = connection.execute("""SELECT * FROM market_cases WHERE order_id=? AND reporter=?
            ORDER BY id DESC""", (order_id, g.account["id"])).fetchall()
        return render_summary("market_activity.html", page="support", row=row, cases=cases)

    def accessible_case(case_id):
        case = db().execute("SELECT * FROM market_cases WHERE id=?", (case_id,)).fetchone()
        operator = g.account_role == "operator" and session.get("role") == "operator"
        if not case or not (operator or case["reporter"] == g.account["id"]):
            abort(404)
        return case, operator

    @market.route("/support/<int:case_id>", methods=["GET", "POST"])
    def support_thread(case_id):
        connection = db()
        case, operator = accessible_case(case_id)
        if request.method == "POST":
            body = request.form.get("message", "").strip()
            if not 1 <= len(body) <= 1500 or "\x00" in body:
                abort(400, "Write a message between 1 and 1,500 characters.")
            with store.write(connection):
                accessible_case(case_id)
                connection.execute("INSERT INTO market_case_messages (case_id,sender,body,created) VALUES (?,?,?,?)",
                                   (case_id, g.account["id"], body, store.now()))
                if case["resolved"]:
                    connection.execute("UPDATE market_cases SET resolved=NULL WHERE id=?", (case_id,))
            return redirect(url_for("market.support_thread", case_id=case_id), code=303)
        messages = connection.execute("SELECT * FROM market_case_messages WHERE case_id=? ORDER BY id", (case_id,)).fetchall()
        with store.write(connection):
            if operator:
                connection.execute("INSERT OR IGNORE INTO market_activity_read VALUES (?, 'support-case', ?)", (g.account["id"], case_id))
            connection.executemany("INSERT OR IGNORE INTO market_activity_read VALUES (?, 'support-message', ?)",
                                   [(g.account["id"], m["id"]) for m in messages if m["sender"] != g.account["id"]])
        reporter = connection.execute("SELECT name FROM accounts WHERE id=?", (case["reporter"],)).fetchone()
        return render_summary("support_thread.html", page="support-thread", case=case, messages=messages,
                               is_operator=operator, reporter_name=(reporter["name"] if reporter and reporter["name"] else ("العميل" if session.get("locale") == "ar" else "Customer")))

    @market.get("/support/<int:case_id>/events")
    def support_events(case_id):
        accessible_case(case_id)
        account_id, account_role = g.account["id"], g.account_role
        cursor = request.args.get("after", "0")
        if not cursor.isdecimal() or len(cursor) > 18:
            abort(400)
        last_id = int(cursor)

        @stream_with_context
        def events():
            nonlocal last_id
            yield "retry: 1000\n\n"
            for tick in range(50):
                account = db().execute("SELECT email, role FROM accounts WHERE id=?", (account_id,)).fetchone()
                if not account or account["email"] == f"deleted-{account_id}@invalid.local" or account["role"] != account_role:
                    yield "event: closed\ndata: access changed\n\n"
                    return
                try:
                    accessible_case(case_id)
                except HTTPException:
                    yield "event: closed\ndata: access changed\n\n"
                    return
                latest = db().execute("SELECT COALESCE(MAX(id), 0) FROM market_case_messages WHERE case_id=?", (case_id,)).fetchone()[0]
                if latest > last_id:
                    last_id = latest
                    yield f"event: message-update\ndata: {last_id}\n\n"
                elif tick % 10 == 0:
                    yield ": heartbeat\n\n"
                time.sleep(.5)
        return Response(events(), mimetype="text/event-stream", headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})

    @market.get("/operator/support")
    def support_queue():
        if g.account_role != "operator" or session.get("role") != "operator":
            abort(403)
        cases = db().execute("SELECT * FROM market_cases ORDER BY resolved IS NOT NULL, id DESC LIMIT 100").fetchall()
        return render_summary("market_activity.html", page="support-queue", cases=cases)

    @market.post("/operator/support/<int:case_id>/resolve")
    def resolve_case(case_id):
        if g.account_role != "operator" or session.get("role") != "operator":
            abort(403)
        with store.write(db()):
            accessible_case(case_id)
            db().execute("UPDATE market_cases SET resolved=? WHERE id=? AND resolved IS NULL", (store.now(), case_id))
            db().execute("INSERT OR IGNORE INTO market_activity_read VALUES (?, 'support-case', ?)", (g.account["id"], case_id))
            db().execute("""INSERT OR IGNORE INTO market_activity_read (account,kind,item)
                SELECT ?, 'support-message', id FROM market_case_messages WHERE case_id=? AND sender!=?""",
                (g.account["id"], case_id, g.account["id"]))
        destination = url_for("market.support_thread", case_id=case_id) if request.form.get("from_thread") == "1" else url_for("market.support_queue")
        return redirect(destination, code=303)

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
