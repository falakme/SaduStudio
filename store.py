import json
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager
from fractions import Fraction

from flask import g

from design import BASE_RULES, POLICY, ROUTES, encode, product_for, shipping_fee


OPERATIONS_EMAIL = "admin@falak.me"
DEMO_MAKERS = ("a", "b", "c")
SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL, locale TEXT NOT NULL, created INTEGER NOT NULL,
    role TEXT NOT NULL DEFAULT 'buyer' CHECK (role IN ('buyer', 'maker', 'operator'))
);
CREATE TABLE IF NOT EXISTS request_limits (
    bucket TEXT PRIMARY KEY, expires INTEGER NOT NULL, hits INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS limit_expiry ON request_limits(expires);
CREATE TABLE IF NOT EXISTS studio_progress (
    workspace TEXT NOT NULL, product TEXT NOT NULL, hashes TEXT NOT NULL, proof TEXT NOT NULL,
    PRIMARY KEY (workspace, product)
);
CREATE TABLE IF NOT EXISTS design_drafts (
    workspace TEXT NOT NULL, scope TEXT NOT NULL, product TEXT NOT NULL,
    base_version INTEGER, recipe TEXT NOT NULL, updated INTEGER NOT NULL,
    PRIMARY KEY (workspace, scope)
);
CREATE TABLE IF NOT EXISTS rules (version INTEGER PRIMARY KEY, rules TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS designs (
    id TEXT PRIMARY KEY, buyer TEXT NOT NULL, resume TEXT NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS designs_by_buyer ON designs(buyer);
CREATE TABLE IF NOT EXISTS revisions (
    design TEXT NOT NULL REFERENCES designs(id), version INTEGER NOT NULL,
    recipe TEXT NOT NULL, PRIMARY KEY (design, version)
);
CREATE TABLE IF NOT EXISTS makers (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, capacity INTEGER NOT NULL,
    baseline INTEGER NOT NULL, min_payout INTEGER NOT NULL, paused INTEGER NOT NULL,
    skills TEXT NOT NULL, last_offered INTEGER
);
CREATE TABLE IF NOT EXISTS workspace_rules (
    workspace TEXT NOT NULL, version INTEGER NOT NULL, rules TEXT NOT NULL,
    PRIMARY KEY (workspace, version)
);
CREATE TABLE IF NOT EXISTS workspace_makers (
    workspace TEXT NOT NULL, id TEXT NOT NULL, name TEXT NOT NULL, capacity INTEGER NOT NULL,
    baseline INTEGER NOT NULL, min_payout INTEGER NOT NULL, paused INTEGER NOT NULL,
    skills TEXT NOT NULL, last_offered INTEGER, PRIMARY KEY (workspace, id)
);
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY, buyer TEXT NOT NULL, design TEXT NOT NULL,
    revision INTEGER NOT NULL, route TEXT NOT NULL, state TEXT NOT NULL,
    cycle INTEGER NOT NULL DEFAULT 1, created INTEGER NOT NULL, review_note TEXT,
    accepted_quote TEXT, attribution INTEGER NOT NULL DEFAULT 0,
    submission_key TEXT, marketplace INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (design, revision) REFERENCES revisions(design, version)
);
CREATE TABLE IF NOT EXISTS offers (
    id TEXT PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders(id),
    maker TEXT NOT NULL REFERENCES makers(id), cycle INTEGER NOT NULL,
    state TEXT NOT NULL, issued INTEGER NOT NULL, expires INTEGER NOT NULL,
    hours INTEGER NOT NULL, payout INTEGER NOT NULL,
    UNIQUE (order_id, maker, cycle)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_accepted_offer ON offers(order_id)
    WHERE state IN ('accepted', 'complete');
CREATE TABLE IF NOT EXISTS quotes (
    id TEXT PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders(id),
    version INTEGER NOT NULL, revision INTEGER NOT NULL, item INTEGER NOT NULL,
    delivery INTEGER NOT NULL, policy TEXT NOT NULL, issued INTEGER NOT NULL,
    expires INTEGER NOT NULL, note TEXT NOT NULL,
    maker_payout INTEGER, materials INTEGER, packaging INTEGER, coordination_fee INTEGER,
    UNIQUE (order_id, version)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders(id),
    at INTEGER NOT NULL, actor TEXT NOT NULL, state TEXT NOT NULL, note TEXT
);
CREATE TABLE IF NOT EXISTS records (
    token TEXT PRIMARY KEY, order_id TEXT NOT NULL UNIQUE REFERENCES orders(id),
    issued INTEGER NOT NULL, revoked INTEGER
);
CREATE TABLE IF NOT EXISTS demo_payments (
    id TEXT PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders(id),
    provider TEXT NOT NULL, result TEXT NOT NULL, amount INTEGER NOT NULL,
    reference TEXT NOT NULL, created INTEGER NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_successful_demo_payment ON demo_payments(order_id) WHERE result = 'success';
CREATE TABLE IF NOT EXISTS earnings_credit (
    order_id TEXT PRIMARY KEY REFERENCES orders(id), maker TEXT NOT NULL,
    amount INTEGER NOT NULL, created INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS weaver_bank_details (
    maker TEXT PRIMARY KEY REFERENCES accounts(id), account_holder TEXT NOT NULL,
    bank_name TEXT NOT NULL, iban TEXT NOT NULL, updated INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS cashout_requests (
    id TEXT PRIMARY KEY, maker TEXT NOT NULL REFERENCES accounts(id), amount INTEGER NOT NULL,
    status TEXT NOT NULL, created INTEGER NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_pending_cashout ON cashout_requests(maker) WHERE status = 'pending';
"""
WINDOW = 28 * 86400
HOLD = 86400
QUOTE_WINDOW = 3 * 86400
SCHEMA_VERSION = 9


def uid():
    return uuid.uuid4().hex


def now():
    return int(time.time())


def initialize(path):
    with sqlite3.connect(path, timeout=10) as db:
        schema_version = db.execute("PRAGMA user_version").fetchone()[0]
        if schema_version > SCHEMA_VERSION:
            raise RuntimeError("Database schema is newer than this Sadu Studio build.")
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SCHEMA)
        db.execute("DROP INDEX IF EXISTS one_live_offer")
        db.execute("INSERT OR IGNORE INTO rules VALUES (?, ?)", (1, encode(BASE_RULES)))
        db.executemany("INSERT OR IGNORE INTO makers VALUES (?, ?, ?, ?, ?, ?, ?, NULL)", [
            ("a", "Mariam", 8, 2, 9500, 0, "diamond,chevron,stripe,step,woven_text"),
            ("b", "Noura", 4, 0, 9000, 0, "diamond,chevron,stripe,step,woven_text"),
            ("c", "Salma", 12, 3, 10000, 0, "diamond,chevron,stripe,step"),
        ])
        db.execute("UPDATE makers SET skills = replace(skills, ',label', ',woven_text') WHERE skills LIKE '%,label'")
        # Additive migrations keep existing named Docker volumes usable.
        account_columns = {row[1] for row in db.execute("PRAGMA table_info(accounts)")}
        if "role" not in account_columns:
            db.execute("ALTER TABLE accounts ADD COLUMN role TEXT NOT NULL DEFAULT 'buyer' "
                       "CHECK (role IN ('buyer', 'maker', 'operator'))")
        if "session_version" not in account_columns:
            db.execute("ALTER TABLE accounts ADD COLUMN session_version INTEGER NOT NULL DEFAULT 0")
        if "name" not in account_columns:
            db.execute("ALTER TABLE accounts ADD COLUMN name TEXT NOT NULL DEFAULT ''")
        db.execute("UPDATE accounts SET role = 'operator' WHERE email = ? AND role != 'operator'",
                   (OPERATIONS_EMAIL,))
        quote_columns = {row[1] for row in db.execute("PRAGMA table_info(quotes)")}
        for name in ("maker_payout", "materials", "packaging", "coordination_fee"):
            if name not in quote_columns:
                db.execute(f"ALTER TABLE quotes ADD COLUMN {name} INTEGER")
        order_columns = {row[1] for row in db.execute("PRAGMA table_info(orders)")}
        if "submission_key" not in order_columns:
            db.execute("ALTER TABLE orders ADD COLUMN submission_key TEXT")
        for name, definition in (("payment_state", "TEXT"), ("payment_reference", "TEXT"),
                                 ("delivery_address", "TEXT"), ("shipping_region", "TEXT"), ("finished_at", "INTEGER"),
                                 ("carrier", "TEXT"), ("fulfilment_issue", "TEXT"),
                                 ("address_snapshot", "TEXT"), ("pickup_code", "TEXT"), ("shipment_reference", "TEXT"),
                                 ("marketplace", "INTEGER NOT NULL DEFAULT 0")):
            if name not in order_columns:
                db.execute(f"ALTER TABLE orders ADD COLUMN {name} {definition}")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_submission_per_workspace "
                   "ON orders(buyer, submission_key) WHERE submission_key IS NOT NULL")
        db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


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


def workspace_rules_for(db, workspace):
    row = db.execute("SELECT rules FROM workspace_rules WHERE workspace = ? ORDER BY version DESC LIMIT 1",
                     (workspace,)).fetchone()
    return json.loads(row["rules"])


def ensure_workspace(db, workspace):
    """Create isolated maker settings and rule history for a workspace."""
    has_rules = db.execute("SELECT 1 FROM workspace_rules WHERE workspace = ? LIMIT 1",
                           (workspace,)).fetchone()
    legacy = db.execute("SELECT 1 FROM designs WHERE buyer = ? LIMIT 1", (workspace,)).fetchone()
    if not has_rules:
        if legacy:
            for row in db.execute("SELECT version, rules FROM rules ORDER BY version"):
                db.execute("INSERT OR IGNORE INTO workspace_rules VALUES (?, ?, ?)",
                           (workspace, row["version"], row["rules"]))
        else:
            db.execute("INSERT OR IGNORE INTO workspace_rules VALUES (?, ?, ?)",
                       (workspace, 1, encode(BASE_RULES)))
    makers_exist = db.execute("SELECT 1 FROM workspace_makers WHERE workspace = ? LIMIT 1",
                              (workspace,)).fetchone()
    if not makers_exist:
        if legacy:
            db.execute("""INSERT OR IGNORE INTO workspace_makers
                (workspace, id, name, capacity, baseline, min_payout, paused, skills, last_offered)
                SELECT ?, id, name, capacity, baseline, min_payout, paused, skills, last_offered FROM makers""",
                       (workspace,))
        else:
            db.executemany("""INSERT OR IGNORE INTO workspace_makers
                (workspace, id, name, capacity, baseline, min_payout, paused, skills, last_offered)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)""", [
                    (workspace, "a", "Mariam", 8, 2, 9500, 0, "diamond,chevron,stripe,step,woven_text"),
                    (workspace, "b", "Noura", 4, 0, 9000, 0, "diamond,chevron,stripe,step,woven_text"),
                    (workspace, "c", "Salma", 12, 3, 10000, 0, "diamond,chevron,stripe,step"),
                ])


def revision(db, design, version=None):
    return db.execute("""
        SELECT designs.*, revisions.version, revisions.recipe FROM designs JOIN revisions
        ON designs.id = revisions.design
        WHERE designs.id = ? AND (? IS NULL OR revisions.version = ?)
        ORDER BY revisions.version DESC LIMIT 1
    """, (design, version, version)).fetchone()


def order_recipes(db, authorized_ids):
    """Batch only caller-authorized orders, always at the commissioned revision."""
    recipes = {}
    ids = list(dict.fromkeys(authorized_ids))
    for offset in range(0, len(ids), 500):
        batch = ids[offset:offset + 500]
        marks = ",".join("?" for _ in batch)
        rows = db.execute(f"""SELECT o.id, r.recipe FROM orders o JOIN revisions r
            ON r.design=o.design AND r.version=o.revision WHERE o.id IN ({marks})""", batch)
        recipes.update((row["id"], json.loads(row["recipe"])) for row in rows)
    return recipes


def order_row(db, order_id):
    return db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()


def change(db, order_id, state, actor, note=None):
    db.execute("UPDATE orders SET state = ? WHERE id = ?", (state, order_id))
    db.execute("INSERT INTO events (order_id, at, actor, state, note) VALUES (?, ?, ?, ?, ?)",
               (order_id, now(), actor, state, note))


def live_offer(db, order_id, maker_id=None):
    return db.execute("""
        SELECT offers.*, makers.name FROM offers JOIN makers ON makers.id = offers.maker
        WHERE order_id = ? AND state IN ('open', 'accepted', 'complete')
          AND (? IS NULL OR offers.maker = ?)
        ORDER BY CASE offers.state WHEN 'accepted' THEN 0 WHEN 'complete' THEN 1 ELSE 2 END,
                 offers.issued, offers.rowid
    """, (order_id, maker_id, maker_id)).fetchone()


def latest_quote(db, order_id):
    return db.execute("SELECT * FROM quotes WHERE order_id = ? ORDER BY version DESC LIMIT 1",
                      (order_id,)).fetchone()


def registered_makers(db):
    return db.execute("""SELECT makers.* FROM makers JOIN accounts ON accounts.id = makers.id
        WHERE accounts.role = 'maker' ORDER BY makers.name""").fetchall()


def usage(db, maker, stamp, workspace=None):
    if workspace is not None:
        return maker["baseline"] + db.execute("""
            SELECT COALESCE(SUM(
                CASE WHEN offers.state = 'open' AND offers.expires > ? THEN offers.hours
                     WHEN offers.state IN ('accepted', 'complete') AND offers.issued > ? THEN offers.hours ELSE 0 END
            ), 0) FROM offers JOIN orders ON orders.id = offers.order_id
            WHERE offers.maker = ? AND orders.buyer = ?
        """, (stamp, stamp - WINDOW, maker["id"], workspace)).fetchone()[0]
    return maker["baseline"] + db.execute("""
        SELECT COALESCE(SUM(
            CASE WHEN state = 'open' AND expires > ? THEN hours
                 WHEN state IN ('accepted', 'complete') AND issued > ? THEN hours ELSE 0 END
        ), 0) FROM offers WHERE maker = ?
    """, (stamp, stamp - WINDOW, maker["id"])).fetchone()[0]


def allocate(db, order_id):
    row = order_row(db, order_id)
    if row["state"] not in ("eligible", "waitlisted", "offer_open"):
        return
    open_count = db.execute("SELECT COUNT(*) FROM offers WHERE order_id = ? AND state = 'open'", (order_id,)).fetchone()[0]
    if open_count >= 10:
        return
    recipe = json.loads(revision(db, row["design"], row["revision"])["recipe"])
    product = product_for(recipe)
    workspace = row["buyer"]
    rules = workspace_rules_for(db, workspace)
    if recipe["rules_version"] != rules["version"]:
        note = "Apply the current studio rules and resubmit."
        db.execute("UPDATE orders SET review_note = ? WHERE id = ?", (note, order_id))
        change(db, order_id, "changes", "system", note)
        return
    required = {band["motif"] for band in recipe["bands"]}
    if recipe["inscription"]:
        required.add("woven_text")
    past_offers = db.execute("SELECT maker, cycle FROM offers WHERE order_id = ?", (order_id,)).fetchall()
    seen = {offer["maker"] for offer in past_offers if offer["cycle"] == row["cycle"]}
    buyer = db.execute("SELECT role FROM accounts WHERE id = ?", (workspace,)).fetchone()
    # Keep seeded offers usable for demo and legacy commissions.
    demo = not buyer or buyer["role"] == "operator" or any(
        offer["maker"] in DEMO_MAKERS for offer in past_offers)
    maker_workspace = workspace if demo else None
    makers = (db.execute("SELECT * FROM workspace_makers WHERE workspace = ?", (workspace,))
              if demo else registered_makers(db))
    stamp = now()
    eligible = []
    for maker in makers:
        # Synthetic small-goods rate cards are quoted per piece.
        small_goods = {"bookmark": {"a": 2400, "b": 2200, "c": 2500},
                       "pillow": {"a": 6200, "b": 6000, "c": 6500}}
        floor = small_goods.get(recipe.get("product", "bookmark"), {}).get(maker["id"], maker["min_payout"])
        products = {skill[8:] for skill in maker["skills"].split(",") if skill.startswith("product:")}
        if products and recipe.get("product", "bookmark") not in products:
            continue
        if (maker["paused"] or maker["capacity"] <= 0 or maker["id"] in seen or floor > product["payout"]
                or not required.issubset(maker["skills"].split(","))):
            continue
        used = usage(db, maker, stamp, maker_workspace)
        if used + product["hours"] <= maker["capacity"]:
            eligible.append((Fraction(used, maker["capacity"]), maker["last_offered"] or 0, maker["id"]))
    if not eligible:
        if not open_count and row["state"] != "waitlisted":
            change(db, order_id, "waitlisted", "system", "No eligible maker is available in this offer cycle.")
        return
    selected = sorted(eligible)[:10 - open_count]
    for ratio, _, maker in selected:
        db.execute("INSERT INTO offers VALUES (?, ?, ?, ?, 'open', ?, ?, ?, ?)",
                   (uid(), order_id, maker, row["cycle"], stamp, stamp + HOLD, product["hours"], product["payout"]))
        if demo:
            db.execute("UPDATE workspace_makers SET last_offered = ? WHERE workspace = ? AND id = ?",
                       (stamp, workspace, maker))
        else:
            db.execute("UPDATE makers SET last_offered = ? WHERE id = ?", (stamp, maker))
    db.execute("INSERT INTO events (order_id, at, actor, state, note) VALUES (?, ?, ?, ?, ?)",
               (order_id, stamp, "allocation", "offer_open",
                f"Request offered to {len(selected)} eligible weaver(s)."))
    db.execute("UPDATE orders SET state = 'offer_open' WHERE id = ?", (order_id,))


def expire(db, workspace=None):
    stamp = now()
    workspace_sql = " AND order_id IN (SELECT id FROM orders WHERE buyer = ?)" if workspace else ""
    params = (stamp, workspace) if workspace else (stamp,)
    expired = db.execute("SELECT * FROM offers WHERE state = 'open' AND expires <= ?" + workspace_sql,
                         params).fetchall()
    for offer in expired:
        db.execute("UPDATE offers SET state = 'expired' WHERE id = ?", (offer["id"],))
    for order_id in {offer["order_id"] for offer in expired}:
        allocate(db, order_id)
    order_sql = "SELECT * FROM orders WHERE state IN ('offer_accepted', 'quote_issued', 'checkout_ready', 'payment_failed')"
    if workspace:
        order_sql += " AND buyer = ?"
        orders = db.execute(order_sql, (workspace,)).fetchall()
    else:
        orders = db.execute(order_sql).fetchall()
    for order in orders:
        quote = latest_quote(db, order["id"])
        offer = live_offer(db, order["id"])
        deadline = quote["expires"] if order["state"] in ("quote_issued", "checkout_ready", "payment_failed") else offer["issued"] + QUOTE_WINDOW
        if deadline <= stamp:
            db.execute("UPDATE offers SET state = 'released' WHERE id = ?", (offer["id"],))
            change(db, order["id"], "waitlisted", "system", "The assignment or quote expired. Capacity was released.")


def issue_quote(db, order, item, delivery, note, components, actor="operator"):
    order_id = order["id"]
    previous = latest_quote(db, order_id)
    if order["state"] == "quote_issued" and (
        previous["item"], previous["delivery"], previous["note"]
    ) == (item, delivery, note) and all(
        previous[key] == components[key]
        for key in ("maker_payout", "materials", "packaging", "coordination_fee")
    ):
        return
    version = previous["version"] + 1 if previous else 1
    stamp = now()
    db.execute("""INSERT INTO quotes
        (id, order_id, version, revision, item, delivery, policy, issued, expires, note,
         maker_payout, materials, packaging, coordination_fee)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
               (uid(), order_id, version, order["revision"], item, delivery,
                POLICY, stamp, stamp + QUOTE_WINDOW, note,
                components["maker_payout"], components["materials"],
                components["packaging"], components["coordination_fee"]))
    change(db, order_id, "quote_issued", actor, f"Quote v{version} issued for design r{order['revision']}.")


def draft_delivery(order):
    if order["route"] == "international":
        return None
    return ROUTES[order["route"]][2]
