import json
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager
from fractions import Fraction

from flask import g

from design import BASE_RULES, POLICY, ROUTES, encode, product_for


SCHEMA = """
CREATE TABLE IF NOT EXISTS rules (version INTEGER PRIMARY KEY, rules TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS designs (
    id TEXT PRIMARY KEY, buyer TEXT NOT NULL, resume TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS revisions (
    design TEXT NOT NULL REFERENCES designs(id), version INTEGER NOT NULL,
    recipe TEXT NOT NULL, PRIMARY KEY (design, version)
);
CREATE TABLE IF NOT EXISTS makers (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, capacity INTEGER NOT NULL,
    baseline INTEGER NOT NULL, min_payout INTEGER NOT NULL, paused INTEGER NOT NULL,
    skills TEXT NOT NULL, last_offered INTEGER
);
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY, buyer TEXT NOT NULL, design TEXT NOT NULL,
    revision INTEGER NOT NULL, route TEXT NOT NULL, state TEXT NOT NULL,
    cycle INTEGER NOT NULL DEFAULT 1, created INTEGER NOT NULL, review_note TEXT,
    accepted_quote TEXT, attribution INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (design, revision) REFERENCES revisions(design, version)
);
CREATE TABLE IF NOT EXISTS offers (
    id TEXT PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders(id),
    maker TEXT NOT NULL REFERENCES makers(id), cycle INTEGER NOT NULL,
    state TEXT NOT NULL, issued INTEGER NOT NULL, expires INTEGER NOT NULL,
    hours INTEGER NOT NULL, payout INTEGER NOT NULL,
    UNIQUE (order_id, maker, cycle)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_live_offer ON offers(order_id)
    WHERE state IN ('open', 'accepted', 'complete');
CREATE TABLE IF NOT EXISTS quotes (
    id TEXT PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders(id),
    version INTEGER NOT NULL, revision INTEGER NOT NULL, item INTEGER NOT NULL,
    delivery INTEGER NOT NULL, policy TEXT NOT NULL, issued INTEGER NOT NULL,
    expires INTEGER NOT NULL, note TEXT NOT NULL, UNIQUE (order_id, version)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders(id),
    at INTEGER NOT NULL, actor TEXT NOT NULL, state TEXT NOT NULL, note TEXT
);
CREATE TABLE IF NOT EXISTS records (
    token TEXT PRIMARY KEY, order_id TEXT NOT NULL UNIQUE REFERENCES orders(id),
    issued INTEGER NOT NULL, revoked INTEGER
);
"""
WINDOW = 28 * 86400
HOLD = 86400
QUOTE_WINDOW = 3 * 86400


def uid():
    return uuid.uuid4().hex


def now():
    return int(time.time())


def initialize(path):
    with sqlite3.connect(path, timeout=10) as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SCHEMA)
        db.execute("INSERT OR IGNORE INTO rules VALUES (?, ?)", (1, encode(BASE_RULES)))
        db.executemany("INSERT OR IGNORE INTO makers VALUES (?, ?, ?, ?, ?, ?, ?, NULL)", [
            ("a", "Mariam", 8, 2, 9500, 0, "diamond,chevron,stripe,step,woven_text"),
            ("b", "Noura", 4, 0, 9000, 0, "diamond,chevron,stripe,step,woven_text"),
            ("c", "Salma", 12, 3, 10000, 0, "diamond,chevron,stripe,step"),
        ])
        db.execute("UPDATE makers SET skills = replace(skills, ',label', ',woven_text') WHERE skills LIKE '%,label'")


def database(path):
    if "db" not in g:
        g.db = sqlite3.connect(path, isolation_level=None, timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@contextmanager
def write(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        db.rollback()
        raise
    else:
        db.commit()


def current_rules(db):
    row = db.execute("SELECT rules FROM rules ORDER BY version DESC LIMIT 1").fetchone()
    return json.loads(row["rules"])


def revision(db, design, version=None):
    return db.execute("""
        SELECT designs.*, revisions.version, revisions.recipe FROM designs JOIN revisions
        ON designs.id = revisions.design
        WHERE designs.id = ? AND (? IS NULL OR revisions.version = ?)
        ORDER BY revisions.version DESC LIMIT 1
    """, (design, version, version)).fetchone()


def order_row(db, order_id):
    return db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()


def change(db, order_id, state, actor, note=None):
    db.execute("UPDATE orders SET state = ? WHERE id = ?", (state, order_id))
    db.execute("INSERT INTO events (order_id, at, actor, state, note) VALUES (?, ?, ?, ?, ?)",
               (order_id, now(), actor, state, note))


def live_offer(db, order_id):
    return db.execute("""
        SELECT offers.*, makers.name FROM offers JOIN makers ON makers.id = offers.maker
        WHERE order_id = ? AND state IN ('open', 'accepted', 'complete')
    """, (order_id,)).fetchone()


def latest_quote(db, order_id):
    return db.execute("SELECT * FROM quotes WHERE order_id = ? ORDER BY version DESC LIMIT 1",
                      (order_id,)).fetchone()


def usage(db, maker, stamp):
    return maker["baseline"] + db.execute("""
        SELECT COALESCE(SUM(
            CASE WHEN state = 'open' AND expires > ? THEN hours
                 WHEN state IN ('accepted', 'complete') AND issued > ? THEN hours ELSE 0 END
        ), 0) FROM offers WHERE maker = ?
    """, (stamp, stamp - WINDOW, maker["id"])).fetchone()[0]


def allocate(db, order_id):
    row = order_row(db, order_id)
    if row["state"] not in ("eligible", "waitlisted"):
        return
    recipe = json.loads(revision(db, row["design"], row["revision"])["recipe"])
    product = product_for(recipe)
    rules = current_rules(db)
    if recipe["rules_version"] != rules["version"]:
        note = "Apply the current studio rules and resubmit."
        db.execute("UPDATE orders SET review_note = ? WHERE id = ?", (note, order_id))
        change(db, order_id, "changes", "system", note)
        return
    required = {band["motif"] for band in recipe["bands"]}
    if recipe["inscription"]:
        required.add("woven_text")
    seen = {offer["maker"] for offer in db.execute(
        "SELECT maker FROM offers WHERE order_id = ? AND cycle = ?", (order_id, row["cycle"]))}
    stamp = now()
    eligible = []
    for maker in db.execute("SELECT * FROM makers WHERE paused = 0 AND capacity > 0"):
        # Synthetic small-goods rate cards are quoted per piece.
        small_goods = {"bookmark": {"a": 2400, "b": 2200, "c": 2500},
                       "pillow": {"a": 6200, "b": 6000, "c": 6500}}
        floor = small_goods.get(recipe.get("product", "bookmark"), {}).get(maker["id"], maker["min_payout"])
        if (maker["id"] in seen or floor > product["payout"]
                or not required.issubset(maker["skills"].split(","))):
            continue
        used = usage(db, maker, stamp)
        if used + product["hours"] <= maker["capacity"]:
            eligible.append((Fraction(used, maker["capacity"]), maker["last_offered"] or 0, maker["id"]))
    if not eligible:
        if row["state"] != "waitlisted":
            change(db, order_id, "waitlisted", "system", "No eligible maker is available in this offer cycle.")
        return
    ratio, _, maker = min(eligible)
    db.execute("INSERT INTO offers VALUES (?, ?, ?, ?, 'open', ?, ?, ?, ?)",
               (uid(), order_id, maker, row["cycle"], stamp, stamp + HOLD, product["hours"], product["payout"]))
    db.execute("UPDATE makers SET last_offered = ? WHERE id = ?", (stamp, maker))
    db.execute("INSERT INTO events (order_id, at, actor, state, note) VALUES (?, ?, ?, ?, ?)",
               (order_id, stamp, "allocation", "offer_open",
                f"Maker {maker.upper()} selected at {float(ratio):.0%} committed before reservation."))
    db.execute("UPDATE orders SET state = 'offer_open' WHERE id = ?", (order_id,))


def expire(db):
    stamp = now()
    for offer in db.execute("SELECT * FROM offers WHERE state = 'open' AND expires <= ?", (stamp,)).fetchall():
        db.execute("UPDATE offers SET state = 'expired' WHERE id = ?", (offer["id"],))
        change(db, offer["order_id"], "eligible", "system", "The maker offer expired.")
        allocate(db, offer["order_id"])
    for order in db.execute("SELECT * FROM orders WHERE state IN ('offer_accepted', 'quote_issued')").fetchall():
        quote = latest_quote(db, order["id"])
        offer = live_offer(db, order["id"])
        deadline = quote["expires"] if order["state"] == "quote_issued" else offer["issued"] + QUOTE_WINDOW
        if deadline <= stamp:
            db.execute("UPDATE offers SET state = 'released' WHERE id = ?", (offer["id"],))
            change(db, order["id"], "waitlisted", "system", "The assignment or quote expired. Capacity was released.")


def issue_quote(db, order, item, delivery, note):
    order_id = order["id"]
    previous = latest_quote(db, order_id)
    if order["state"] == "quote_issued" and (
        previous["item"], previous["delivery"], previous["note"]
    ) == (item, delivery, note):
        return
    version = previous["version"] + 1 if previous else 1
    stamp = now()
    db.execute("INSERT INTO quotes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (uid(), order_id, version, order["revision"], item, delivery,
                POLICY, stamp, stamp + QUOTE_WINDOW, note))
    change(db, order_id, "quote_issued", "operator", f"Quote v{version} issued for design r{order['revision']}.")


def draft_delivery(order):
    return ROUTES[order["route"]][2]
