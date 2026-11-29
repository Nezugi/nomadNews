#!/usr/bin/env python3
# nomadNews — main.py
# Central library: Database, Sessions, Permissions, Helper functions
# Used by all .mu pages via: import sys, os; sys.path.insert(0, os.path.dirname(__file__)); import main as m

import sqlite3
import hashlib
import hmac
import secrets
import os
import json
import re
from datetime import datetime, timedelta, timezone

# ─────────────────────────────────────────────
# CONFIGURATION — adjust here
# ─────────────────────────────────────────────
storage_path = "/home/user/.nomadNews"        # Path to database — specify actual user!
files_path   = "/home/user/.nomadnetwork/storage/files/news"  # Backup export/import dir — must match the node's storage/files, specify actual user!
page_path    = ":/page/news"                  # Node path — must start with :
file_path    = ":/file/news"                  # Node download path for files_path — must start with :
site_name        = "nomadNews"                    # Display name
site_description = "Community news portal"        # Short description
node_homepage = ":/page/index.mu"             # Node homepage

SESSION_TTL_DAYS   = 7
BREAKING_NEWS_TTL_HOURS = 24
MAX_BREAKING_NEWS  = 3
# ─────────────────────────────────────────────

DB_PATH = os.path.join(storage_path, "news.db")


def get_db():
    os.makedirs(storage_path, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    # Every .mu request is its own fresh process (per the whole suite's CGI
    # model); concurrent requests hitting the same DB file would otherwise
    # fail immediately with "database is locked" instead of briefly waiting.
    con.execute("PRAGMA busy_timeout=10000")
    return con


def init_db():
    con = get_db()
    c = con.cursor()

    c.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        username      TEXT    NOT NULL UNIQUE,
        pw_hash       TEXT    NOT NULL,
        pw_salt       TEXT    NOT NULL,
        identity_hash TEXT    DEFAULT '',
        display_name  TEXT    DEFAULT '',
        bio           TEXT    DEFAULT '',
        lxmf_address  TEXT    DEFAULT '',
        editor_title  TEXT    DEFAULT '',
        is_admin      INTEGER DEFAULT 0,
        registered_at TEXT    DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS user_permissions (
        user_id            INTEGER PRIMARY KEY REFERENCES users(id),
        can_comment        INTEGER DEFAULT 0,
        can_vote           INTEGER DEFAULT 0,
        can_submit_article INTEGER DEFAULT 0,
        can_create_list    INTEGER DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS groups (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        name        TEXT    NOT NULL UNIQUE,
        description TEXT    DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS user_groups (
        user_id  INTEGER NOT NULL REFERENCES users(id),
        group_id INTEGER NOT NULL REFERENCES groups(id),
        PRIMARY KEY (user_id, group_id)
    );

    CREATE TABLE IF NOT EXISTS categories (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        slug        TEXT    NOT NULL UNIQUE,
        name        TEXT    NOT NULL,
        description TEXT    DEFAULT '',
        icon        TEXT    DEFAULT '*',
        color       TEXT    DEFAULT '777',
        sort_order  INTEGER DEFAULT 0,
        visibility  TEXT    DEFAULT 'public'   -- 'public' | 'restricted'
    );

    CREATE TABLE IF NOT EXISTS category_groups (
        category_id INTEGER NOT NULL REFERENCES categories(id),
        group_id    INTEGER NOT NULL REFERENCES groups(id),
        PRIMARY KEY (category_id, group_id)
    );

    CREATE TABLE IF NOT EXISTS category_permissions (
        user_id             INTEGER NOT NULL REFERENCES users(id),
        category_id         INTEGER NOT NULL REFERENCES categories(id),
        can_write           INTEGER DEFAULT 0,
        can_publish         INTEGER DEFAULT 0,
        can_edit_own        INTEGER DEFAULT 0,
        can_edit_others      INTEGER DEFAULT 0,
        can_delete          INTEGER DEFAULT 0,
        can_breaking_news   INTEGER DEFAULT 0,
        can_approve_editors INTEGER DEFAULT 0,
        can_moderate_comments INTEGER DEFAULT 0,
        PRIMARY KEY (user_id, category_id)
    );

    CREATE TABLE IF NOT EXISTS tags (
        id   INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT    NOT NULL UNIQUE
    );

    CREATE TABLE IF NOT EXISTS articles (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        category_id     INTEGER NOT NULL REFERENCES categories(id),
        title           TEXT    NOT NULL,
        teaser          TEXT    DEFAULT '',
        body            TEXT    NOT NULL,
        sources         TEXT    DEFAULT '',
        author_mode     TEXT    NOT NULL DEFAULT 'self',   -- 'self' | 'other'
        author_name     TEXT    DEFAULT '',
        submitted_by    INTEGER NOT NULL REFERENCES users(id),
        status          TEXT    NOT NULL DEFAULT 'pending', -- pending|scheduled|published|rejected|withdrawn
        publish_at      TEXT    DEFAULT NULL,
        published_at    TEXT    DEFAULT NULL,
        rejection_reason TEXT   DEFAULT '',
        reviewed_by     INTEGER REFERENCES users(id),
        reviewed_at     TEXT    DEFAULT NULL,
        is_breaking     INTEGER DEFAULT 0,
        breaking_set_at TEXT    DEFAULT NULL,
        pinned_until    TEXT    DEFAULT NULL,
        views           INTEGER DEFAULT 0,
        edited_at       TEXT    DEFAULT NULL,
        edited_by       INTEGER REFERENCES users(id),
        withdrawn_reason TEXT   DEFAULT '',
        withdrawn_by    INTEGER REFERENCES users(id),
        withdrawn_at    TEXT    DEFAULT NULL,
        created_at      TEXT    DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS article_tags (
        article_id INTEGER NOT NULL REFERENCES articles(id),
        tag_id     INTEGER NOT NULL REFERENCES tags(id),
        PRIMARY KEY (article_id, tag_id)
    );

    CREATE TABLE IF NOT EXISTS article_views (
        article_id  INTEGER NOT NULL REFERENCES articles(id),
        viewer_key  TEXT    NOT NULL,
        viewed_date TEXT    NOT NULL,
        PRIMARY KEY (article_id, viewer_key, viewed_date)
    );

    CREATE TABLE IF NOT EXISTS comments (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        article_id INTEGER NOT NULL REFERENCES articles(id),
        parent_id  INTEGER REFERENCES comments(id),
        user_id    INTEGER NOT NULL REFERENCES users(id),
        body       TEXT    NOT NULL,
        is_deleted INTEGER DEFAULT 0,
        created_at TEXT    DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS comment_votes (
        comment_id INTEGER NOT NULL REFERENCES comments(id),
        user_id    INTEGER NOT NULL REFERENCES users(id),
        value      INTEGER NOT NULL,   -- 1 or -1
        PRIMARY KEY (comment_id, user_id)
    );

    CREATE TABLE IF NOT EXISTS editor_applications (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER NOT NULL REFERENCES users(id),
        category_id INTEGER NOT NULL REFERENCES categories(id),
        message     TEXT    DEFAULT '',
        status      TEXT    NOT NULL DEFAULT 'pending',  -- pending|approved|rejected
        reviewed_by INTEGER REFERENCES users(id),
        reviewed_at TEXT    DEFAULT NULL,
        created_at  TEXT    DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS lists (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id    INTEGER NOT NULL REFERENCES users(id),
        name       TEXT    NOT NULL,
        created_at TEXT    DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS list_items (
        list_id    INTEGER NOT NULL REFERENCES lists(id),
        article_id INTEGER NOT NULL REFERENCES articles(id),
        added_at   TEXT    DEFAULT (datetime('now')),
        PRIMARY KEY (list_id, article_id)
    );

    CREATE TABLE IF NOT EXISTS sessions (
        token      TEXT    PRIMARY KEY,
        user_id    INTEGER NOT NULL REFERENCES users(id),
        expires_at TEXT    NOT NULL
    );

    CREATE TABLE IF NOT EXISTS settings (
        key   TEXT PRIMARY KEY,
        value TEXT DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS login_failures (
        username     TEXT PRIMARY KEY,
        attempts     INTEGER DEFAULT 0,
        last_attempt TEXT,
        locked_until TEXT
    );

    CREATE TABLE IF NOT EXISTS action_log (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        key        TEXT NOT NULL,   -- e.g. "user:5", "identity:<hash>", "global"
        action     TEXT NOT NULL,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS lxmf_submissions (
        id               INTEGER PRIMARY KEY AUTOINCREMENT,
        sender_hash      TEXT    NOT NULL,
        matched_user_id  INTEGER REFERENCES users(id),
        category_text    TEXT    DEFAULT '',
        title            TEXT    DEFAULT '',
        outcome          TEXT    NOT NULL,   -- 'published' | 'pending' | 'rejected'
        reason           TEXT    DEFAULT '',
        article_id       INTEGER REFERENCES articles(id),
        created_at       TEXT    DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS wipe_attempts (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        sender_hash TEXT    NOT NULL,
        step        INTEGER NOT NULL,   -- 1 or 2
        success     INTEGER NOT NULL,
        created_at  TEXT    DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS category_subscriptions (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        sender_hash   TEXT    NOT NULL,
        category_id   INTEGER NOT NULL REFERENCES categories(id),
        subscribed_at TEXT    DEFAULT (datetime('now')),
        UNIQUE(sender_hash, category_id)
    );
    """)

    con.commit()

    # Seed default categories on first run
    if not c.execute("SELECT id FROM categories LIMIT 1").fetchone():
        c.executemany(
            "INSERT INTO categories (slug,name,icon,color,sort_order) VALUES (?,?,?,?,?)",
            [
                ("lokal",     "Local",         "@", "4af", 1),
                ("politik",   "Politics",      "#", "ca4", 2),
                ("technik",   "Technology",    "~", "4be", 3),
                ("gemeinschaft", "Community",  "+", "1a6", 4),
                ("diverses",  "Misc",          "*", "777", 5),
            ]
        )
        con.commit()

    _migrate_column(c, "user_permissions", "can_edit_about", "INTEGER DEFAULT 0")
    _migrate_column(c, "user_permissions", "can_manage_backup", "INTEGER DEFAULT 0")
    _migrate_column(c, "articles", "breaking_headline", "TEXT DEFAULT ''")
    # Mirror mode: mirrored comments have no real local account to attribute
    # to, so — same as articles' author_mode='other'/author_name — a plain
    # display-name text field stands in. score is precomputed by the origin
    # (SUM of its own comment_votes) and carried over as-is; NULL here means
    # "not mirrored, compute live from comment_votes" (see get_comment_score()).
    _migrate_column(c, "comments", "author_name", "TEXT DEFAULT ''")
    _migrate_column(c, "comments", "score", "INTEGER DEFAULT NULL")
    # LXMF address linking: an address only counts once its owner proved
    # control of it by sending the profile's one-time code from it (see
    # link_lxmf_address()).
    _migrate_column(c, "users", "lxmf_verified", "INTEGER DEFAULT 0")
    _migrate_column(c, "users", "lxmf_verify_code", "TEXT DEFAULT ''")
    _migrate_column(c, "users", "lxmf_verify_code_at", "TEXT DEFAULT NULL")
    con.commit()
    _migrate_lxmf_addresses_v1(c)
    con.commit()

    con.close()


def _migrate_lxmf_addresses_v1(cursor):
    """One-time cleanup of the former free-text profile field. Values that
    aren't a 32-hex address could never have matched an LXMF sender (and
    could carry Micron markup into the profile page), so they're cleared;
    valid ones are normalized and kept, but stay UNVERIFIED — nothing ever
    proved the account owner controls that address, so it's ignored for
    BACKUP rights, submission attribution and web subscriptions until the
    owner links it via VERIFY (their profile shows how)."""
    flag = "schema_lxmf_address_v1"
    if cursor.execute("SELECT 1 FROM settings WHERE key=?", (flag,)).fetchone():
        return
    cursor.execute("UPDATE users SET lxmf_verified=0")
    rows = cursor.execute("SELECT id, lxmf_address FROM users WHERE lxmf_address != ''").fetchall()
    for r in rows:
        norm = normalize_lxmf_address(r[1])
        cursor.execute("UPDATE users SET lxmf_address=?, lxmf_verified=0 WHERE id=?", (norm or "", r[0]))
    cursor.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?, '1')", (flag,))


def _migrate_column(cursor, table, column, col_def):
    existing = [r[1] for r in cursor.execute(f"PRAGMA table_info({table})")]
    if column not in existing:
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")


# ─────────────────────────────────────────────
# Passive Cleanup — on every import
# ─────────────────────────────────────────────
def cleanup():
    now = _now()
    today = _today()
    con = get_db()
    con.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
    # 24h is comfortably past the longest rate-limit window (1h, for
    # per-identity registration), so nothing still-relevant is ever purged.
    log_cutoff = (datetime.utcnow() - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%S")
    con.execute("DELETE FROM action_log WHERE created_at < ?", (log_cutoff,))
    # article_views only exists for same-day view-count dedup (see
    # record_view()) — a row for a past date can never be matched again, so
    # keeping it serves no function, just a permanent per-viewer reading
    # history sitting on disk for no reason. Purged daily like action_log.
    con.execute("DELETE FROM article_views WHERE viewed_date < ?", (today,))
    con.commit()
    con.close()
    promote_due_scheduled_articles()


def promote_due_scheduled_articles():
    """Flips every 'scheduled' article whose publish_at has passed to
    'published'. Before this existed nothing ever made that transition, and
    every listing filters on status='published' — scheduled articles simply
    never appeared. published_at is set to the scheduled time (not the
    moment of promotion), so ordering reflects when it was meant to go out
    no matter whether the first request after that time came a minute or a
    day later. Runs from cleanup() on every page request, and from the LXMF
    bot before digests/LATEST, since the bot is a long-running process that
    only imports main.py once. Returns the number of articles promoted."""
    now = _now()
    con = get_db()
    cur = con.execute(
        "UPDATE articles SET status='published', published_at=publish_at "
        "WHERE status='scheduled' AND publish_at IS NOT NULL AND publish_at <= ?",
        (now,)
    )
    con.commit()
    promoted = cur.rowcount
    con.close()
    return promoted


# ─────────────────────────────────────────────
# Password
# ─────────────────────────────────────────────
# PBKDF2-HMAC-SHA256 rather than a single unstretched SHA256 round — every
# password-like secret in the app (WIPE, LXMF publish, mirror export; user
# login passwords no longer exist, see register_user_identity()) goes
# through these two functions, so this upgrade covers all of them at once.
# 600k (current OWASP guidance) measured ~0.9s per check on the target
# Raspberry Pi 4 — too slow for a smooth admin action. 200k is still a
# 200,000x cost increase over the original single round while staying
# around ~0.3s, which is fine for these low-frequency checks (WIPE
# messages, LXMF publish, mirror export handshake — none are hot paths).
PBKDF2_ITERATIONS = 200_000


def hash_password(password, salt=None):
    if salt is None:
        salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), PBKDF2_ITERATIONS).hex()
    return h, salt


def check_password(password, pw_hash, pw_salt):
    h, _ = hash_password(password, pw_salt)
    # constant-time comparison: == stops at the first differing character
    return hmac.compare_digest(h, pw_hash or "")


# ─────────────────────────────────────────────
# LXMF direct-publish password
# ─────────────────────────────────────────────
# Shared secret that lets an LXMF submission skip the review queue and
# publish immediately (see lxmf_bot.py). Stored hashed, not in plaintext,
# because the settings table is included wholesale in export_backup() and
# files_path is a node download link with no access control — the same
# reasoning that already applies to every other password in the suite.
LXMF_PUBLISH_PW_HASH_KEY = "lxmf_publish_pw_hash"
LXMF_PUBLISH_PW_SALT_KEY = "lxmf_publish_pw_salt"


def set_lxmf_publish_password(password):
    h, salt = hash_password(password)
    set_setting(LXMF_PUBLISH_PW_HASH_KEY, h)
    set_setting(LXMF_PUBLISH_PW_SALT_KEY, salt)


def lxmf_publish_password_is_set():
    return bool(get_setting(LXMF_PUBLISH_PW_HASH_KEY, ""))


def verify_lxmf_publish_password(candidate):
    pw_hash = get_setting(LXMF_PUBLISH_PW_HASH_KEY, "")
    pw_salt = get_setting(LXMF_PUBLISH_PW_SALT_KEY, "")
    if not pw_hash:
        return False
    return check_password(candidate, pw_hash, pw_salt)


# ─────────────────────────────────────────────
# Emergency wipe (see lxmf_bot.py — LXMF-only, WIPE command)
# ─────────────────────────────────────────────
# Two-password, two-message, same-sender-bound destruction of the entire
# database and all files. Disabled by default even once both passwords are
# set — the separate enable flag is a deliberate extra safety gate.
WIPE_PW1_HASH_KEY      = "wipe_pw1_hash"
WIPE_PW1_SALT_KEY      = "wipe_pw1_salt"
WIPE_PW2_HASH_KEY      = "wipe_pw2_hash"
WIPE_PW2_SALT_KEY      = "wipe_pw2_salt"
WIPE_ENABLED_KEY       = "wipe_enabled"
WIPE_PENDING_SENDER_KEY = "wipe_pending_sender"
WIPE_PENDING_SINCE_KEY  = "wipe_pending_since"
WIPE_PENDING_WINDOW_SECONDS = 15 * 60


def set_wipe_passwords(pw1, pw2):
    h1, s1 = hash_password(pw1)
    h2, s2 = hash_password(pw2)
    set_setting(WIPE_PW1_HASH_KEY, h1)
    set_setting(WIPE_PW1_SALT_KEY, s1)
    set_setting(WIPE_PW2_HASH_KEY, h2)
    set_setting(WIPE_PW2_SALT_KEY, s2)


def wipe_passwords_are_set():
    return bool(get_setting(WIPE_PW1_HASH_KEY, "")) and bool(get_setting(WIPE_PW2_HASH_KEY, ""))


def wipe_is_enabled():
    return wipe_passwords_are_set() and get_setting(WIPE_ENABLED_KEY, "0") == "1"


def set_wipe_enabled(enabled):
    set_setting(WIPE_ENABLED_KEY, "1" if enabled else "0")


def verify_wipe_password1(candidate):
    pw_hash = get_setting(WIPE_PW1_HASH_KEY, "")
    pw_salt = get_setting(WIPE_PW1_SALT_KEY, "")
    if not pw_hash:
        return False
    return check_password(candidate, pw_hash, pw_salt)


def verify_wipe_password2(candidate):
    pw_hash = get_setting(WIPE_PW2_HASH_KEY, "")
    pw_salt = get_setting(WIPE_PW2_SALT_KEY, "")
    if not pw_hash:
        return False
    return check_password(candidate, pw_hash, pw_salt)


def set_wipe_pending(sender_hash):
    set_setting(WIPE_PENDING_SENDER_KEY, sender_hash)
    set_setting(WIPE_PENDING_SINCE_KEY, _now())


def get_wipe_pending():
    """Returns (sender_hash, since_iso) if a not-yet-expired pending wipe
    exists, else (None, None). Backed by settings (not memory) so a bot
    restart between message 1 and message 2 doesn't silently drop it —
    the whole scenario this feature exists for is the server being under
    duress, which is exactly when the bot might get restarted mid-flow."""
    sender = get_setting(WIPE_PENDING_SENDER_KEY, "")
    since_raw = get_setting(WIPE_PENDING_SINCE_KEY, "")
    if not sender or not since_raw:
        return None, None
    try:
        since_dt = datetime.strptime(since_raw, "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None, None
    if _dt_now() - since_dt > timedelta(seconds=WIPE_PENDING_WINDOW_SECONDS):
        return None, None
    return sender, since_raw


def clear_wipe_pending():
    set_setting(WIPE_PENDING_SENDER_KEY, "")
    set_setting(WIPE_PENDING_SINCE_KEY, "")


# ─────────────────────────────────────────────
# Mirror mode (see lxmf_bot.py — LXMF-only, MIRROR_EXPORT/MIRROR_DATA)
# ─────────────────────────────────────────────
# A node can be both an origin (letting other nodes mirror it) and a mirror
# (pulling content from another node) at the same time — the two roles are
# independent settings and independently switched on/off.
MIRROR_EXPORT_PW_HASH_KEY   = "mirror_export_pw_hash"
MIRROR_EXPORT_PW_SALT_KEY   = "mirror_export_pw_salt"
MIRROR_EXPORT_ENABLED_KEY   = "mirror_export_enabled"

MIRROR_ENABLED_KEY          = "mirror_enabled"
MIRROR_ORIGIN_ADDRESS_KEY   = "mirror_origin_address"
MIRROR_ORIGIN_PW_KEY        = "mirror_origin_pw"
MIRROR_ORIGIN_SITE_NAME_KEY = "mirror_origin_site_name"
MIRROR_SYNC_INTERVAL_KEY    = "mirror_sync_interval_minutes"
MIRROR_LAST_SYNC_AT_KEY     = "mirror_last_sync_at"
MIRROR_LAST_ATTEMPT_AT_KEY  = "mirror_last_attempt_at"
MIRROR_SYNC_INTERVAL_DEFAULT_MINUTES = 60
MIRROR_SYNC_INTERVAL_FLOOR_MINUTES   = 5   # admin fat-fingering "0" shouldn't hammer the origin


def set_mirror_export_password(password):
    h, salt = hash_password(password)
    set_setting(MIRROR_EXPORT_PW_HASH_KEY, h)
    set_setting(MIRROR_EXPORT_PW_SALT_KEY, salt)


def mirror_export_password_is_set():
    return bool(get_setting(MIRROR_EXPORT_PW_HASH_KEY, ""))


def verify_mirror_export_password(candidate):
    pw_hash = get_setting(MIRROR_EXPORT_PW_HASH_KEY, "")
    pw_salt = get_setting(MIRROR_EXPORT_PW_SALT_KEY, "")
    if not pw_hash:
        return False
    return check_password(candidate, pw_hash, pw_salt)


def mirror_export_is_enabled():
    return mirror_export_password_is_set() and get_setting(MIRROR_EXPORT_ENABLED_KEY, "0") == "1"


def set_mirror_export_enabled(enabled):
    set_setting(MIRROR_EXPORT_ENABLED_KEY, "1" if enabled else "0")


def mirror_is_enabled():
    return (get_setting(MIRROR_ENABLED_KEY, "0") == "1"
            and bool(get_setting(MIRROR_ORIGIN_ADDRESS_KEY, ""))
            and bool(get_setting(MIRROR_ORIGIN_PW_KEY, "")))


def set_mirror_config(origin_address, origin_pw, interval_minutes):
    set_setting(MIRROR_ORIGIN_ADDRESS_KEY, origin_address.strip().lower())
    set_setting(MIRROR_ORIGIN_PW_KEY, origin_pw)
    set_setting(MIRROR_SYNC_INTERVAL_KEY, str(interval_minutes))


def set_mirror_enabled(enabled):
    set_setting(MIRROR_ENABLED_KEY, "1" if enabled else "0")


def mirror_sync_interval_seconds():
    try:
        minutes = int(get_setting(MIRROR_SYNC_INTERVAL_KEY, ""))
    except (ValueError, TypeError):
        minutes = MIRROR_SYNC_INTERVAL_DEFAULT_MINUTES
    return max(minutes, MIRROR_SYNC_INTERVAL_FLOOR_MINUTES) * 60


MIRROR_CONTENT_USERNAME = "mirror-content"


def get_or_create_mirror_content_user():
    """Shared, non-loginable pseudo-account (empty pw_hash/pw_salt, same
    convention as LXMF_FALLBACK_USERNAME / the WIPE 'system' user) that every
    mirrored article/comment's FK points to. Never used for display —
    author_mode='other'/author_name (articles) and comments.author_name
    always take priority, see author_display()/comment_author_display()."""
    con = get_db()
    row = con.execute("SELECT id FROM users WHERE username=?", (MIRROR_CONTENT_USERNAME,)).fetchone()
    if row:
        con.close()
        return row["id"]
    con.execute(
        "INSERT INTO users(username,pw_hash,pw_salt,display_name) VALUES(?,?,?,?)",
        (MIRROR_CONTENT_USERNAME, "", "", "Mirrored Content")
    )
    uid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    con.commit()
    con.close()
    return uid


# Tables that a mirror sync fully replaces every cycle — deliberately just
# the content tables, never users/settings/sessions/etc. Delete order is
# reversed() of this (children before parents); insert order is this list.
MIRROR_CONTENT_TABLES = ["categories", "tags", "articles", "article_tags", "comments"]


def get_mirror_export_data():
    """Origin role: builds the JSON payload sent in reply to a MIRROR_EXPORT
    request. Only visibility='public' categories and their status='published'
    articles are included — restricted (group-gated) categories are never
    exported, since a mirror has no logins/groups to keep them non-public
    with. Authors are denormalized to plain display-name text (the mirror
    has no matching real accounts); internal review/edit FKs are dropped."""
    con = get_db()
    categories = [dict(r) for r in con.execute(
        "SELECT * FROM categories WHERE visibility='public'"
    ).fetchall()]
    cat_ids = [c["id"] for c in categories]

    articles = []
    if cat_ids:
        placeholders = ",".join("?" * len(cat_ids))
        articles = [dict(r) for r in con.execute(
            f"SELECT * FROM articles WHERE status='published' AND category_id IN ({placeholders})",
            cat_ids
        ).fetchall()]

    for a in articles:
        if not (a["author_mode"] == "other" and a["author_name"]):
            submitter = con.execute(
                "SELECT username, editor_title FROM users WHERE id=?", (a["submitted_by"],)
            ).fetchone()
            a["author_name"] = (submitter["editor_title"] or submitter["username"]) if submitter else "Unknown"
        a["author_mode"] = "other"
        a["submitted_by"] = None    # filled in with the mirror pseudo user on apply
        a["reviewed_by"] = None
        a["edited_by"] = None
        a["withdrawn_by"] = None

    article_ids = [a["id"] for a in articles]
    tags, article_tags = [], []
    if article_ids:
        placeholders = ",".join("?" * len(article_ids))
        article_tags = [dict(r) for r in con.execute(
            f"SELECT * FROM article_tags WHERE article_id IN ({placeholders})", article_ids
        ).fetchall()]
        tag_ids = sorted({t["tag_id"] for t in article_tags})
        if tag_ids:
            tplaceholders = ",".join("?" * len(tag_ids))
            tags = [dict(r) for r in con.execute(
                f"SELECT * FROM tags WHERE id IN ({tplaceholders})", tag_ids
            ).fetchall()]

    comments = []
    if article_ids:
        placeholders = ",".join("?" * len(article_ids))
        rows = con.execute(
            f"SELECT * FROM comments WHERE article_id IN ({placeholders}) AND is_deleted=0",
            article_ids
        ).fetchall()
        retained_ids = {r["id"] for r in rows}
        for r in rows:
            c = dict(r)
            if not c["author_name"]:
                author = con.execute(
                    "SELECT username, editor_title FROM users WHERE id=?", (c["user_id"],)
                ).fetchone()
                c["author_name"] = (author["editor_title"] or author["username"]) if author else "Unknown"
            c["user_id"] = None
            c["score"] = get_comment_score(c["id"])
            # A reply whose parent was deleted (and so excluded above) is
            # promoted to top-level instead of carrying a dangling parent_id.
            if c["parent_id"] not in retained_ids:
                c["parent_id"] = None
            comments.append(c)

    con.close()
    return {
        "origin_site_name": site_name,
        "generated_at": _now(),
        "categories": categories,
        "tags": tags,
        "articles": articles,
        "article_tags": article_tags,
        "comments": comments,
    }


def _table_columns(con, table):
    return {r[1] for r in con.execute(f"PRAGMA table_info({table})")}


def _insert_rows(con, table, rows, overrides=None):
    """Bulk-insert untrusted rows (mirror payload / backup file) safely.
    Values were always bound as parameters, but column NAMES came straight
    from the JSON keys and were spliced into the SQL text — a crafted key
    like 'title) VALUES(1);DROP TABLE users;--' was SQL injection. Only
    keys that are real columns of `table` (from PRAGMA table_info) are
    used; unknown keys are ignored, which also keeps payloads from a newer
    schema version (extra columns) importable. Values must be plain
    scalars. `table` itself is never untrusted (callers pass constants).
    Returns the number of rows inserted."""
    if not isinstance(rows, list):
        raise ValueError(f"'{table}' must be a list of rows")
    valid = _table_columns(con, table)
    count = 0
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"'{table}' contains a row that is not an object")
        row = dict(row)
        if overrides:
            row.update(overrides)
        cols = [c for c in row if isinstance(c, str) and c in valid]
        if not cols:
            continue
        for c in cols:
            v = row[c]
            if v is not None and not isinstance(v, (str, int, float)):
                raise ValueError(f"'{table}.{c}' has an unsupported value type")
        con.execute(
            f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
            [row[c] for c in cols]
        )
        count += 1
    return count


def apply_mirror_sync_data(payload):
    """Mirror role: full-replace of MIRROR_CONTENT_TABLES from a
    MIRROR_EXPORT payload, inside one transaction — same pattern as
    import_backup(), scoped to content tables and re-attributing every
    author to the shared mirror-content pseudo user. Returns (ok, message)."""
    if not isinstance(payload, dict):
        return False, "Mirror sync failed, nothing was changed: payload is not an object"
    con = get_db()
    try:
        mirror_uid = get_or_create_mirror_content_user()
        con.execute("PRAGMA foreign_keys=OFF")
        for table in reversed(MIRROR_CONTENT_TABLES):
            con.execute(f"DELETE FROM {table}")

        # Review/edit/withdraw FKs are forced to NULL as well: the origin
        # already sends them as None, but a mirror must never trust the
        # payload to point them at real local accounts.
        _insert_rows(con, "categories", payload.get("categories", []))
        _insert_rows(con, "tags", payload.get("tags", []))
        _insert_rows(con, "articles", payload.get("articles", []),
                     {"submitted_by": mirror_uid, "reviewed_by": None,
                      "edited_by": None, "withdrawn_by": None})
        _insert_rows(con, "article_tags", payload.get("article_tags", []))
        _insert_rows(con, "comments", payload.get("comments", []), {"user_id": mirror_uid})

        con.commit()
    except Exception as e:
        con.rollback()
        con.close()
        return False, f"Mirror sync failed, nothing was changed: {e}"
    con.close()
    set_setting(MIRROR_LAST_SYNC_AT_KEY, _now())
    set_setting(MIRROR_ORIGIN_SITE_NAME_KEY, payload.get("origin_site_name", ""))
    return True, (f"Synced {len(payload.get('articles', []))} articles, "
                  f"{len(payload.get('comments', []))} comments.")


def mirror_disable_and_keep():
    set_mirror_enabled(False)


def mirror_disable_and_reset():
    """Turns mirror mode off AND wipes all mirrored content, reseeding the
    default categories exactly like a brand-new install (same seed list as
    init_db()'s first-run block) — the operator explicitly chose 'start
    fresh' over 'keep the last mirrored snapshot'."""
    set_mirror_enabled(False)
    con = get_db()
    try:
        con.execute("PRAGMA foreign_keys=OFF")
        for table in reversed(MIRROR_CONTENT_TABLES):
            con.execute(f"DELETE FROM {table}")
        con.executemany(
            "INSERT INTO categories (slug,name,icon,color,sort_order) VALUES (?,?,?,?,?)",
            [
                ("lokal",        "Local",        "@", "4af", 1),
                ("politik",      "Politics",     "#", "ca4", 2),
                ("technik",      "Technology",   "~", "4be", 3),
                ("gemeinschaft", "Community",    "+", "1a6", 4),
                ("diverses",     "Misc",         "*", "777", 5),
            ]
        )
        con.commit()
    finally:
        con.close()


# ─────────────────────────────────────────────
# Generic action rate-limiting & sitewide caps (admin/limits.mu)
# ─────────────────────────────────────────────
# Reticulum gives no IP address to key off, and identities are free to
# generate, so per-user limits are a speed bump against scripted flooding
# by an already-authorized account, not a hard guarantee against a
# determined attacker running many throwaway accounts — the sitewide caps
# (total rows, total users, requests/minute) are the actual backstop
# against that, since they don't depend on telling users apart at all.
# Every limit below has a hardcoded fallback but is meant to be tuned from
# admin/limits.mu — the defaults are sized for comfortable, sustained
# headroom on a Raspberry Pi 4 (4-core Cortex-A72 @ 1.5GHz): each request
# is a fresh Python process (interpreter startup + SQLite), so the
# meaningful ceiling is requests/minute, not raw CPU throughput.
LIMIT_DEFAULTS = {
    "rl_comment_count":            5,      # comments per window, per user
    "rl_comment_window":           60,
    "rl_vote_count":               20,     # votes per window, per user
    "rl_vote_window":              60,
    "rl_article_count":            3,      # articles per window, per user
    "rl_article_window":           300,
    "rl_lxmf_sender_count":        3,      # LXMF submissions per window, per unmatched sender hash
    "rl_lxmf_sender_window":       300,
    "rl_lxmf_global_count":        10,     # LXMF submissions per window, sitewide, from unmatched senders
    "rl_lxmf_global_window":       300,
    "rl_lxmf_backup_count":        3,      # LXMF backup requests per window, per user
    "rl_lxmf_backup_window":       3600,
    "rl_wipe_attempt_count":       3,      # WIPE command attempts per window, per sender (never sitewide — see wipe_attempt_rate_ok)
    "rl_wipe_attempt_window":      1800,
    "rl_mirror_export_count":      10,     # MIRROR_EXPORT requests per window, per sender
    "rl_mirror_export_window":     3600,
    "rl_pw_fail_sender_count":     5,      # wrong LXMF publish / mirror export passwords per window, per sender
    "rl_pw_fail_sender_window":    3600,
    "rl_pw_fail_global_count":     30,     # same, sitewide (sender identities are free to create)
    "rl_pw_fail_global_window":    3600,
    "rl_register_global_count":    10,     # registrations per window, sitewide
    "rl_register_global_window":   60,
    "rl_register_identity_count":  2,      # registrations per window, per identity
    "rl_register_identity_window": 3600,
    "rl_view_count":                30,    # article views *counted* per window, per viewer
    "rl_view_window":               60,
    "rl_sitewide_views_per_min":    120,   # article view *requests* per minute, sitewide — the actual load guard
    "rl_subscribe_count":          10,     # SUBSCRIBE/UNSUBSCRIBE commands per window, per sender
    "rl_subscribe_window":         300,
    "rl_latest_count":             10,     # LATEST requests per window, per sender
    "rl_latest_window":            300,
    "max_total_comments":          50000,  # sitewide hard cap, new comments blocked once reached
    "max_total_votes":             200000,
    "max_total_users":             5000,   # sitewide hard cap, new registrations blocked once reached
    "max_total_subscriptions":     20000,  # sitewide hard cap, new SUBSCRIBEs blocked once reached
    "rl_lxmf_verify_count":        5,      # VERIFY attempts per window, per sender
    "rl_lxmf_verify_window":       3600,
    "rl_lxmf_verify_global_count": 60,     # VERIFY attempts per window, sitewide
    "rl_lxmf_verify_global_window": 3600,
}


def get_limit(key):
    """Admin-tunable value from settings, falling back to LIMIT_DEFAULTS."""
    raw = get_setting(key, "")
    try:
        return int(raw)
    except (ValueError, TypeError):
        return LIMIT_DEFAULTS[key]


def _rate_limit_ok(key, action, limit, window_seconds):
    cutoff = (_dt_now() - timedelta(seconds=window_seconds)).strftime("%Y-%m-%dT%H:%M:%S")
    con = get_db()
    count = con.execute(
        "SELECT COUNT(*) FROM action_log WHERE key=? AND action=? AND created_at > ?",
        (key, action, cutoff)
    ).fetchone()[0]
    con.close()
    return count < limit


def _record_action(key, action):
    con = get_db()
    con.execute("INSERT INTO action_log(key,action,created_at) VALUES(?,?,?)", (key, action, _now()))
    con.commit()
    con.close()


def _table_count(table):
    con = get_db()
    count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    con.close()
    return count


def comment_rate_ok(user_id):
    return _rate_limit_ok(f"user:{user_id}", "comment", get_limit("rl_comment_count"), get_limit("rl_comment_window"))


def record_comment_action(user_id):
    _record_action(f"user:{user_id}", "comment")


def comments_at_capacity():
    return _table_count("comments") >= get_limit("max_total_comments")


def article_rate_ok(user_id):
    return _rate_limit_ok(f"user:{user_id}", "article", get_limit("rl_article_count"), get_limit("rl_article_window"))


def record_article_action(user_id):
    _record_action(f"user:{user_id}", "article")


def lxmf_sender_rate_ok(sender_hash):
    """Per-sender-hash limit for LXMF submissions from senders with no
    matching account. Deliberately NOT the same bucket as article_rate_ok()
    — every unmatched sender is attributed to one shared fallback user, so
    reusing article_rate_ok(fallback_user_id) here would let one spammer's
    submissions exhaust the quota for every other anonymous sender too."""
    return _rate_limit_ok(f"lxmfsender:{sender_hash}", "article",
                           get_limit("rl_lxmf_sender_count"), get_limit("rl_lxmf_sender_window"))


def record_lxmf_sender_action(sender_hash):
    _record_action(f"lxmfsender:{sender_hash}", "article")


def lxmf_global_rate_ok():
    """Sitewide backstop for LXMF submissions from unmatched senders —
    generating a new Reticulum identity is free, so the per-sender limit
    alone isn't enough to stop a flood from many different sender hashes."""
    return _rate_limit_ok("global", "lxmf_submit",
                           get_limit("rl_lxmf_global_count"), get_limit("rl_lxmf_global_window"))


def record_lxmf_global_action():
    _record_action("global", "lxmf_submit")


def lxmf_backup_rate_ok(user_id):
    return _rate_limit_ok(f"user:{user_id}", "lxmf_backup",
                           get_limit("rl_lxmf_backup_count"), get_limit("rl_lxmf_backup_window"))


def record_lxmf_backup_action(user_id):
    _record_action(f"user:{user_id}", "lxmf_backup")


def wipe_attempt_rate_ok(sender_hash):
    """Per-sender lockout for WIPE command attempts. Deliberately per-sender,
    NEVER sitewide — a sitewide lockout would itself be a denial-of-service
    against this emergency feature: anyone who merely suspects it exists
    could lock out the real operator during an actual emergency by sending
    three wrong guesses from any throwaway identity."""
    return _rate_limit_ok(f"wipe:{sender_hash}", "wipe_attempt",
                           get_limit("rl_wipe_attempt_count"), get_limit("rl_wipe_attempt_window"))


def record_wipe_attempt(sender_hash, step, success):
    """Logs every WIPE command attempt (never the guessed password) for the
    admin early-warning panel, and counts it toward the per-sender lockout."""
    _record_action(f"wipe:{sender_hash}", "wipe_attempt")
    con = get_db()
    con.execute(
        "INSERT INTO wipe_attempts(sender_hash,step,success) VALUES(?,?,?)",
        (sender_hash, step, 1 if success else 0)
    )
    con.commit()
    con.close()


def get_wipe_attempts(limit=50):
    con = get_db()
    rows = con.execute(
        "SELECT * FROM wipe_attempts ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    con.close()
    return rows


def mirror_export_rate_ok(sender_hash):
    return _rate_limit_ok(f"mirrorexport:{sender_hash}", "mirror_export",
                           get_limit("rl_mirror_export_count"), get_limit("rl_mirror_export_window"))


def record_mirror_export_action(sender_hash):
    _record_action(f"mirrorexport:{sender_hash}", "mirror_export")


# Wrong-password lockout for the two LXMF features protected by a shared
# password (direct publishing, mirror export). Before this, a wrong guess
# was never counted: the publish path returned before any rate limit, and
# MIRROR_EXPORT only recorded *successful* requests — unlimited online
# guessing, each guess also costing ~0.3 s of PBKDF2 CPU in the bot.
# Two tiers, per kind ("publish" / "mirror"), checked BEFORE the password
# is verified so a locked-out sender burns no CPU and learns nothing (even
# the right password is refused while locked out):
#   * per sender hash   — stops one identity from guessing
#   * sitewide          — Reticulum identities are free, so per-sender
#                         alone can be sidestepped by rotating identities.
# Unlike WIPE (deliberately never sitewide, see wipe_attempt_rate_ok) a
# sitewide lockout here only pauses direct publishing / mirror export for
# the window — submitting for review keeps working — which is an
# acceptable price for making brute force impractical.
PASSWORD_FAILURE_KINDS = ("publish", "mirror")


def password_failure_ok(sender_hash, kind):
    assert kind in PASSWORD_FAILURE_KINDS
    action = f"{kind}_pw_fail"
    return (_rate_limit_ok(f"pwfail:{sender_hash}", action,
                           get_limit("rl_pw_fail_sender_count"), get_limit("rl_pw_fail_sender_window"))
            and _rate_limit_ok("global", action,
                               get_limit("rl_pw_fail_global_count"), get_limit("rl_pw_fail_global_window")))


def record_password_failure(sender_hash, kind):
    assert kind in PASSWORD_FAILURE_KINDS
    action = f"{kind}_pw_fail"
    _record_action(f"pwfail:{sender_hash}", action)
    _record_action("global", action)


def vote_rate_ok(user_id):
    return _rate_limit_ok(f"user:{user_id}", "vote", get_limit("rl_vote_count"), get_limit("rl_vote_window"))


def record_vote_action(user_id):
    _record_action(f"user:{user_id}", "vote")


def votes_at_capacity():
    return _table_count("comment_votes") >= get_limit("max_total_votes")


def register_rate_ok(identity_hash=""):
    if not _rate_limit_ok("global", "register", get_limit("rl_register_global_count"), get_limit("rl_register_global_window")):
        return False
    if identity_hash and not _rate_limit_ok(
        f"identity:{identity_hash}", "register",
        get_limit("rl_register_identity_count"), get_limit("rl_register_identity_window")
    ):
        return False
    return True


def record_register_action(identity_hash=""):
    _record_action("global", "register")
    if identity_hash:
        _record_action(f"identity:{identity_hash}", "register")


def users_at_capacity():
    return _table_count("users") >= get_limit("max_total_users")


def view_rate_ok(viewer_key):
    """Per-viewer limit on *counted* views — unidentified anonymous
    visitors all share the 'anon' bucket (no reliable per-viewer key for
    them), so they're exempted here and covered by sitewide_view_rate_ok()
    instead; otherwise one anonymous visitor's browsing could lock every
    other anonymous visitor out of having their views counted."""
    if viewer_key == "anon":
        return True
    return _rate_limit_ok(f"viewer:{viewer_key}", "view", get_limit("rl_view_count"), get_limit("rl_view_window"))


def record_view_action(viewer_key):
    if viewer_key != "anon":
        _record_action(f"viewer:{viewer_key}", "view")


def sitewide_view_rate_ok():
    """The real load guard: caps total article-view *requests* per minute
    regardless of who's asking, since per-viewer limits alone can't stop
    many different (cheaply-generated) identities from collectively
    overwhelming the server."""
    return _rate_limit_ok("global", "view", get_limit("rl_sitewide_views_per_min"), 60)


def record_sitewide_view():
    _record_action("global", "view")


# ─────────────────────────────────────────────
# Sessions
# ─────────────────────────────────────────────
def create_session(user_id):
    token = secrets.token_hex(32)
    expires = (_dt_now() + timedelta(days=SESSION_TTL_DAYS)).strftime("%Y-%m-%dT%H:%M:%S")
    con = get_db()
    con.execute("INSERT INTO sessions(token,user_id,expires_at) VALUES(?,?,?)",
                (token, user_id, expires))
    con.commit()
    con.close()
    return token


def get_session_user(token):
    if not token:
        return None
    con = get_db()
    row = con.execute(
        "SELECT u.* FROM sessions s JOIN users u ON s.user_id=u.id "
        "WHERE s.token=? AND s.expires_at > ?",
        (token, _now())
    ).fetchone()
    con.close()
    return row


def delete_session(token):
    con = get_db()
    con.execute("DELETE FROM sessions WHERE token=?", (token,))
    con.commit()
    con.close()


# ─────────────────────────────────────────────
# Users
# ─────────────────────────────────────────────
def _apply_default_permissions(user_id, con):
    """Copy the admin-configured defaults into a freshly-registered user's row."""
    defaults = (
        int(get_setting("default_can_comment", "0")),
        int(get_setting("default_can_vote", "0")),
        int(get_setting("default_can_submit_article", "0")),
        int(get_setting("default_can_create_list", "0")),
    )
    con.execute(
        "INSERT OR IGNORE INTO user_permissions(user_id,can_comment,can_vote,can_submit_article,can_create_list) "
        "VALUES(?,?,?,?,?)",
        (user_id,) + defaults
    )


def get_user_by_name(username):
    con = get_db()
    row = con.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    con.close()
    return row


def get_user_by_id(user_id):
    con = get_db()
    row = con.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    con.close()
    return row


def find_user_by_lxmf_address(hex_address):
    """The account whose VERIFIED linked LXMF address this is, so a known
    sender's submissions are attributed to their real account and BACKUP
    rights can be checked. Unverified addresses never match: before
    linking required proof, anyone could put someone else's (publicly
    shown) address on their own profile and have that person's LXMF
    submissions appear under their name."""
    hex_address = normalize_lxmf_address(hex_address)
    if not hex_address:
        return None
    con = get_db()
    row = con.execute(
        "SELECT * FROM users WHERE lxmf_address=? AND lxmf_verified=1 ORDER BY id LIMIT 1",
        (hex_address,)
    ).fetchone()
    con.close()
    return row


LXMF_FALLBACK_USERNAME = "lxmf-submissions"


def get_or_create_lxmf_fallback_user():
    """Returns the id of the shared pseudo-account used to attribute LXMF
    submissions from senders with no matching lxmf_address on file. Empty
    pw_hash/pw_salt means login always fails (same 'identity-only account'
    pattern used for imported users elsewhere in the suite)."""
    con = get_db()
    row = con.execute(
        "SELECT id FROM users WHERE username=?", (LXMF_FALLBACK_USERNAME,)
    ).fetchone()
    if row:
        con.close()
        return row["id"]
    con.execute(
        "INSERT INTO users(username,pw_hash,pw_salt,display_name) VALUES(?,?,?,?)",
        (LXMF_FALLBACK_USERNAME, "", "", "LXMF Submission")
    )
    user_id = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    con.commit()
    con.close()
    return user_id


def update_profile(user_id, display_name, bio):
    """The LXMF address is no longer a free-text profile field — it is set
    only by link_lxmf_address() once ownership is proven."""
    con = get_db()
    con.execute(
        "UPDATE users SET display_name=?, bio=? WHERE id=?",
        (escape_micron(display_name), escape_micron(bio), user_id)
    )
    con.commit()
    con.close()


# ─────────────────────────────────────────────
# LXMF address linking (proof of ownership)
# ─────────────────────────────────────────────
# Flow: the user's own profile page shows a one-time code; they send
# "VERIFY/-/<code>" from their LXMF client to the bot; the bot links the
# address the (signature-verified, see lxmf_bot.message_is_authentic)
# message came from. No address is ever typed in, so there's nothing to
# validate or mistype (destination address vs. identity hash) and no way
# to claim an address you don't control.
#
# Reverse risk: someone guessing ANOTHER user's code from their own
# address would get their address linked to that account (incl. its
# BACKUP rights). Hence 64-bit random codes, 24 h lifetime, single use, a
# per-sender and a sitewide attempt limit — and the code is only ever shown
# on the owner's own profile page.
LXMF_VERIFY_CODE_TTL_HOURS = 24


def normalize_lxmf_address(raw):
    """32-hex LXMF address in lowercase, '' for empty input, None if
    invalid. Tolerates the <...> brackets and separators clients add."""
    raw = (raw or "").strip()
    if not raw:
        return ""
    cleaned = re.sub(r"[<>:\s]", "", raw).lower()
    if len(cleaned) == 32 and all(c in "0123456789abcdef" for c in cleaned):
        return cleaned
    return None


def verified_lxmf_address(user):
    """The user's linked address if it is verified, else ''."""
    if not user or not user["lxmf_verified"]:
        return ""
    return normalize_lxmf_address(user["lxmf_address"]) or ""


def get_lxmf_verify_code(user_id, renew=False):
    """The user's current linking code; a new one if none exists, it
    expired, or renew=True."""
    con = get_db()
    row = con.execute("SELECT lxmf_verify_code, lxmf_verify_code_at FROM users WHERE id=?",
                      (user_id,)).fetchone()
    code = row["lxmf_verify_code"] if row else ""
    created = None
    if row and row["lxmf_verify_code_at"]:
        try:
            created = datetime.strptime(row["lxmf_verify_code_at"][:19], "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            created = None
    expired = created is None or _dt_now() - created > timedelta(hours=LXMF_VERIFY_CODE_TTL_HOURS)
    if renew or not code or expired:
        code = secrets.token_hex(8)
        con.execute("UPDATE users SET lxmf_verify_code=?, lxmf_verify_code_at=? WHERE id=?",
                    (code, _now(), user_id))
        con.commit()
    con.close()
    return code


def lxmf_verify_rate_ok(sender_hash):
    return (_rate_limit_ok(f"verify:{sender_hash}", "lxmf_verify",
                           get_limit("rl_lxmf_verify_count"), get_limit("rl_lxmf_verify_window"))
            and _rate_limit_ok("global", "lxmf_verify",
                               get_limit("rl_lxmf_verify_global_count"),
                               get_limit("rl_lxmf_verify_global_window")))


def record_lxmf_verify_attempt(sender_hash):
    _record_action(f"verify:{sender_hash}", "lxmf_verify")
    _record_action("global", "lxmf_verify")


def link_lxmf_address(sender_hex, code):
    """Links sender_hex to the account whose valid code this is. The
    address can be linked to one account only: linking it elsewhere
    removes it from any other account (the sender just proved they control
    it). Returns (ok, message for the LXMF reply)."""
    address = normalize_lxmf_address(sender_hex)
    code = (code or "").strip().lower()
    if not address or not re.fullmatch(r"[0-9a-f]{16}", code):
        return False, "That isn't a valid verification code. Copy it exactly from your profile page."
    cutoff = (_dt_now() - timedelta(hours=LXMF_VERIFY_CODE_TTL_HOURS)).strftime("%Y-%m-%dT%H:%M:%S")
    con = get_db()
    user = con.execute(
        "SELECT id, username FROM users WHERE lxmf_verify_code=? AND lxmf_verify_code_at >= ?",
        (code, cutoff)
    ).fetchone()
    if not user:
        con.close()
        return False, ("Unknown or expired verification code. Open your profile page "
                       "for a current one (codes are valid 24 hours and work once).")
    con.execute("UPDATE users SET lxmf_address='', lxmf_verified=0 WHERE lxmf_address=? AND id!=?",
                (address, user["id"]))
    con.execute("UPDATE users SET lxmf_address=?, lxmf_verified=1, lxmf_verify_code='', "
                "lxmf_verify_code_at=NULL WHERE id=?", (address, user["id"]))
    con.commit()
    con.close()
    return True, f"Done — this LXMF address is now linked to the nomadNews account '{user['username']}'."


def unlink_lxmf_address(user_id):
    con = get_db()
    con.execute("UPDATE users SET lxmf_address='', lxmf_verified=0 WHERE id=?", (user_id,))
    con.commit()
    con.close()


# ─────────────────────────────────────────────
# Identity Auth
# ─────────────────────────────────────────────
def get_remote_identity():
    """Return the connecting client's identity hash, or '' if not identified."""
    return os.environ.get("remote_identity", "").strip().lower()


def is_valid_identity(identity_hash):
    """Check that the identity hash is a valid 32-char hex string."""
    if not identity_hash or len(identity_hash) != 32:
        return False
    return all(c in "0123456789abcdef" for c in identity_hash.lower())


def get_user_by_identity(identity_hash):
    """Return user row for the given identity hash, or None."""
    if not is_valid_identity(identity_hash):
        return None
    con = get_db()
    row = con.execute(
        "SELECT * FROM users WHERE identity_hash=?", (identity_hash.lower(),)
    ).fetchone()
    con.close()
    return row


def register_user_identity(username, identity_hash):
    """Register a new user with username + identity hash only (no password).
    Returns (user_id, None) on success, else (None, error message)."""
    username      = username.strip()[:32] if username else ""
    identity_hash = identity_hash.strip().lower() if identity_hash else ""

    if not username:
        return None, "Username must not be empty."
    if len(username) < 3:
        return None, "Username must be at least 3 characters."
    if not is_valid_identity(identity_hash):
        return None, "No valid identity detected. Enable 'Identify to Nodes' in NomadNet settings."

    con = get_db()
    if con.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone():
        con.close()
        return None, "Username already taken."
    if con.execute("SELECT id FROM users WHERE identity_hash=?", (identity_hash,)).fetchone():
        con.close()
        return None, "This identity is already linked to an account."

    # Empty pw_hash/pw_salt mark an identity-only account (see check_password).
    con.execute(
        "INSERT INTO users(username,pw_hash,pw_salt,identity_hash) VALUES(?,?,?,?)",
        (username, "", "", identity_hash)
    )
    user_id = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    _apply_default_permissions(user_id, con)
    con.commit()
    con.close()
    return user_id, None


def admin_set_identity(user_id, identity_hash):
    """Admin-only recovery path: link (or replace) a user's node identity
    directly, without that user needing to browse in with it detected
    themselves. Needed now that password login no longer exists — an
    account with no linked identity has no way back in on its own, and
    can't just re-register under the same username either (already taken).
    Same validation/uniqueness rules as register_user_identity(). Returns
    (ok, message)."""
    identity_hash = (identity_hash or "").strip().lower()
    if not is_valid_identity(identity_hash):
        return False, "Not a valid 32-character hex identity hash."
    con = get_db()
    existing = con.execute(
        "SELECT username FROM users WHERE identity_hash=? AND id!=?", (identity_hash, user_id)
    ).fetchone()
    if existing:
        con.close()
        return False, f"This identity is already linked to '{existing['username']}'."
    con.execute("UPDATE users SET identity_hash=? WHERE id=?", (identity_hash, user_id))
    con.commit()
    con.close()
    return True, "Identity linked."


def admin_clear_identity(user_id):
    con = get_db()
    con.execute("UPDATE users SET identity_hash='' WHERE id=?", (user_id,))
    con.commit()
    con.close()


def login_by_identity(identity_hash):
    """Try to log in via identity hash. Returns (user, token) or (None, None)."""
    user = get_user_by_identity(identity_hash)
    if not user:
        return None, None
    token = create_session(user["id"])
    return user, token


# ─────────────────────────────────────────────
# User-level permissions (comment/vote/submit/list — not editorial)
# ─────────────────────────────────────────────
def get_user_permissions(user_id):
    con = get_db()
    row = con.execute("SELECT * FROM user_permissions WHERE user_id=?", (user_id,)).fetchone()
    con.close()
    return row


def set_user_permissions(user_id, can_comment, can_vote, can_submit_article, can_create_list,
                          can_edit_about=0, can_manage_backup=0):
    con = get_db()
    con.execute("""
        INSERT INTO user_permissions(user_id,can_comment,can_vote,can_submit_article,can_create_list,can_edit_about,can_manage_backup)
        VALUES(?,?,?,?,?,?,?)
        ON CONFLICT(user_id) DO UPDATE SET
            can_comment=excluded.can_comment, can_vote=excluded.can_vote,
            can_submit_article=excluded.can_submit_article, can_create_list=excluded.can_create_list,
            can_edit_about=excluded.can_edit_about, can_manage_backup=excluded.can_manage_backup
    """, (user_id, can_comment, can_vote, can_submit_article, can_create_list, can_edit_about, can_manage_backup))
    con.commit()
    con.close()


def can_comment(user):
    if not user:
        return False
    if user["is_admin"]:
        return True
    p = get_user_permissions(user["id"])
    return bool(p and p["can_comment"])


def can_vote(user):
    if not user:
        return False
    if user["is_admin"]:
        return True
    p = get_user_permissions(user["id"])
    return bool(p and p["can_vote"])


def can_submit_article(user):
    if not user:
        return False
    if user["is_admin"]:
        return True
    p = get_user_permissions(user["id"])
    return bool(p and p["can_submit_article"])


def can_create_list(user):
    if not user:
        return False
    if user["is_admin"]:
        return True
    p = get_user_permissions(user["id"])
    return bool(p and p["can_create_list"])


def can_edit_about(user):
    if not user:
        return False
    if user["is_admin"]:
        return True
    p = get_user_permissions(user["id"])
    return bool(p and p["can_edit_about"])


def can_manage_backup(user):
    if not user:
        return False
    if user["is_admin"]:
        return True
    p = get_user_permissions(user["id"])
    return bool(p and p["can_manage_backup"])


# ─────────────────────────────────────────────
# Category-scoped editorial permissions
# ─────────────────────────────────────────────
def get_cat_perm(user_id, category_id):
    con = get_db()
    row = con.execute(
        "SELECT * FROM category_permissions WHERE user_id=? AND category_id=?",
        (user_id, category_id)
    ).fetchone()
    con.close()
    return row


def set_cat_perm(user_id, category_id, can_write_, can_publish_, can_edit_own_,
                  can_edit_others_, can_delete_, can_breaking_news_,
                  can_approve_editors_, can_moderate_comments_):
    con = get_db()
    con.execute("""
        INSERT INTO category_permissions
            (user_id,category_id,can_write,can_publish,can_edit_own,can_edit_others,
             can_delete,can_breaking_news,can_approve_editors,can_moderate_comments)
        VALUES(?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(user_id,category_id) DO UPDATE SET
            can_write=excluded.can_write, can_publish=excluded.can_publish,
            can_edit_own=excluded.can_edit_own, can_edit_others=excluded.can_edit_others,
            can_delete=excluded.can_delete, can_breaking_news=excluded.can_breaking_news,
            can_approve_editors=excluded.can_approve_editors,
            can_moderate_comments=excluded.can_moderate_comments
    """, (user_id, category_id, can_write_, can_publish_, can_edit_own_,
          can_edit_others_, can_delete_, can_breaking_news_,
          can_approve_editors_, can_moderate_comments_))
    con.commit()
    con.close()


def _cat_flag(user, category_id, column):
    if not user:
        return False
    if user["is_admin"]:
        return True
    cp = get_cat_perm(user["id"], category_id)
    return bool(cp and cp[column])


def can_write(user, category_id):
    return _cat_flag(user, category_id, "can_write")


def can_publish(user, category_id):
    return _cat_flag(user, category_id, "can_publish")


def can_edit_own(user, category_id):
    return _cat_flag(user, category_id, "can_edit_own")


def can_edit_others(user, category_id):
    return _cat_flag(user, category_id, "can_edit_others")


def can_delete_article(user, category_id):
    return _cat_flag(user, category_id, "can_delete")


def can_breaking_news(user, category_id):
    return _cat_flag(user, category_id, "can_breaking_news")


def can_approve_editors(user, category_id):
    return _cat_flag(user, category_id, "can_approve_editors")


def can_moderate_comments(user, category_id):
    return _cat_flag(user, category_id, "can_moderate_comments")


def is_editor_anywhere(user):
    """True if the user holds at least one editorial right in any category."""
    if not user:
        return False
    if user["is_admin"]:
        return True
    con = get_db()
    row = con.execute("""
        SELECT 1 FROM category_permissions WHERE user_id=? AND
        (can_write OR can_publish OR can_edit_own OR can_edit_others OR
         can_delete OR can_breaking_news OR can_approve_editors OR can_moderate_comments)
        LIMIT 1
    """, (user["id"],)).fetchone()
    con.close()
    return row is not None


def can_moderate_anywhere(user):
    """True if the user holds can_moderate_comments in at least one category."""
    if not user:
        return False
    if user["is_admin"]:
        return True
    con = get_db()
    row = con.execute(
        "SELECT 1 FROM category_permissions WHERE user_id=? AND can_moderate_comments LIMIT 1",
        (user["id"],)
    ).fetchone()
    con.close()
    return row is not None


def get_editor_categories(user):
    """Categories where the user holds at least one editorial right."""
    if not user:
        return []
    con = get_db()
    if user["is_admin"]:
        rows = con.execute("SELECT * FROM categories ORDER BY sort_order,name").fetchall()
    else:
        rows = con.execute("""
            SELECT c.* FROM categories c JOIN category_permissions cp ON cp.category_id=c.id
            WHERE cp.user_id=? AND
            (cp.can_write OR cp.can_publish OR cp.can_edit_own OR cp.can_edit_others OR
             cp.can_delete OR cp.can_breaking_news OR cp.can_approve_editors OR cp.can_moderate_comments)
            ORDER BY c.sort_order, c.name
        """, (user["id"],)).fetchall()
    con.close()
    return rows


EDITOR_RIGHTS_EXISTS = """EXISTS (
    SELECT 1 FROM category_permissions cp
    WHERE cp.user_id=u.id AND
        (cp.can_write OR cp.can_publish OR cp.can_edit_own OR cp.can_edit_others OR
         cp.can_delete OR cp.can_breaking_news OR cp.can_approve_editors OR cp.can_moderate_comments)
)"""


def get_editors_page(limit=10, offset=0):
    """Every user who is an admin or holds at least one editorial right
    somewhere, each with their total published self-authored article count,
    sorted by that count descending (most prolific first) — for editors.mu.
    Article counts are computed via a grouped subquery rather than a plain
    JOIN against category_permissions, since a user with rights on several
    categories would otherwise produce one permissions row per category and
    silently multiply their article count."""
    con = get_db()
    rows = con.execute(f"""
        SELECT u.*, COALESCE(ac.article_count, 0) as article_count
        FROM users u
        LEFT JOIN (
            SELECT submitted_by, COUNT(*) as article_count
            FROM articles
            WHERE author_mode='self' AND status='published'
            GROUP BY submitted_by
        ) ac ON ac.submitted_by = u.id
        WHERE u.is_admin=1 OR {EDITOR_RIGHTS_EXISTS}
        ORDER BY article_count DESC, u.username
        LIMIT ? OFFSET ?
    """, (limit, offset)).fetchall()
    con.close()
    return rows


def count_editors():
    con = get_db()
    count = con.execute(f"""
        SELECT COUNT(*) FROM users u
        WHERE u.is_admin=1 OR {EDITOR_RIGHTS_EXISTS}
    """).fetchone()[0]
    con.close()
    return count


# ─────────────────────────────────────────────
# Groups & category visibility
# ─────────────────────────────────────────────
def get_groups():
    con = get_db()
    rows = con.execute("SELECT * FROM groups ORDER BY name").fetchall()
    con.close()
    return rows


def get_group(group_id):
    con = get_db()
    row = con.execute("SELECT * FROM groups WHERE id=?", (group_id,)).fetchone()
    con.close()
    return row


def create_group(name, description=""):
    con = get_db()
    con.execute("INSERT INTO groups(name,description) VALUES(?,?)",
                (escape_micron(name), escape_micron(description)))
    con.commit()
    con.close()


def get_user_groups(user_id):
    con = get_db()
    rows = con.execute(
        "SELECT g.* FROM groups g JOIN user_groups ug ON ug.group_id=g.id WHERE ug.user_id=?",
        (user_id,)
    ).fetchall()
    con.close()
    return rows


def set_user_in_group(user_id, group_id, member):
    con = get_db()
    if member:
        con.execute("INSERT OR IGNORE INTO user_groups(user_id,group_id) VALUES(?,?)",
                    (user_id, group_id))
    else:
        con.execute("DELETE FROM user_groups WHERE user_id=? AND group_id=?", (user_id, group_id))
    con.commit()
    con.close()


def get_category_groups(category_id):
    con = get_db()
    rows = con.execute(
        "SELECT g.* FROM groups g JOIN category_groups cg ON cg.group_id=g.id WHERE cg.category_id=?",
        (category_id,)
    ).fetchall()
    con.close()
    return rows


def set_category_in_group(category_id, group_id, allowed):
    con = get_db()
    if allowed:
        con.execute("INSERT OR IGNORE INTO category_groups(category_id,group_id) VALUES(?,?)",
                    (category_id, group_id))
    else:
        con.execute("DELETE FROM category_groups WHERE category_id=? AND group_id=?",
                    (category_id, group_id))
    con.commit()
    con.close()


def can_see_category(user, category):
    """Category visibility check: 'public' categories are visible to everyone;
    'restricted' categories require membership in one of the category's groups.
    Admins always see everything."""
    if category["visibility"] != "restricted":
        return True
    if not user:
        return False
    if user["is_admin"]:
        return True
    con = get_db()
    row = con.execute("""
        SELECT 1 FROM category_groups cg
        JOIN user_groups ug ON ug.group_id=cg.group_id AND ug.user_id=?
        WHERE cg.category_id=? LIMIT 1
    """, (user["id"], category["id"])).fetchone()
    con.close()
    return row is not None


# ─────────────────────────────────────────────
# Categories
# ─────────────────────────────────────────────
def get_categories():
    con = get_db()
    rows = con.execute("SELECT * FROM categories ORDER BY sort_order, name").fetchall()
    con.close()
    return rows


def get_visible_categories(user):
    return [c for c in get_categories() if can_see_category(user, c)]


def get_category(cat_id):
    con = get_db()
    row = con.execute("SELECT * FROM categories WHERE id=?", (cat_id,)).fetchone()
    con.close()
    return row


def get_category_by_slug(slug):
    con = get_db()
    row = con.execute("SELECT * FROM categories WHERE slug=?", (slug,)).fetchone()
    con.close()
    return row


def find_category_by_text(text):
    """Case-insensitive match against a category's slug or display name.
    Used by the LXMF submission bot, where a human types a free-text
    category instead of picking from a list."""
    text = (text or "").strip().lower()
    if not text:
        return None
    con = get_db()
    row = con.execute(
        "SELECT * FROM categories WHERE LOWER(slug)=? OR LOWER(name)=?",
        (text, text)
    ).fetchone()
    con.close()
    return row


# ─────────────────────────────────────────────
# Category subscriptions & daily digest (see lxmf_bot.py — SUBSCRIBE/
# UNSUBSCRIBE/SUBSCRIPTIONS commands, digest_loop())
# ─────────────────────────────────────────────
# Subscriptions are keyed purely by LXMF sender hash — no site account
# needed, matching the "auch ohne Registrierung" requirement. Only public
# categories are ever subscribable (enforced by the caller in lxmf_bot.py,
# same reasoning as the mirror feature's public-only export): a restricted
# category's group membership can't be reliably checked for an address with
# no login, and a later-revoked membership wouldn't retroactively end an
# LXMF subscription.
def subscribe_rate_ok(sender_hash):
    return _rate_limit_ok(f"subscribe:{sender_hash}", "subscribe",
                           get_limit("rl_subscribe_count"), get_limit("rl_subscribe_window"))


def record_subscribe_action(sender_hash):
    _record_action(f"subscribe:{sender_hash}", "subscribe")


def latest_rate_ok(sender_hash):
    return _rate_limit_ok(f"latest:{sender_hash}", "latest",
                           get_limit("rl_latest_count"), get_limit("rl_latest_window"))


def record_latest_action(sender_hash):
    _record_action(f"latest:{sender_hash}", "latest")


def subscriptions_at_capacity():
    return _table_count("category_subscriptions") >= get_limit("max_total_subscriptions")


def subscribe_to_category(sender_hash, category_id):
    con = get_db()
    con.execute(
        "INSERT OR IGNORE INTO category_subscriptions(sender_hash,category_id) VALUES (?,?)",
        (sender_hash, category_id)
    )
    con.commit()
    con.close()


def unsubscribe_from_category(sender_hash, category_id):
    """Returns True if a subscription actually existed and was removed."""
    con = get_db()
    cur = con.execute(
        "DELETE FROM category_subscriptions WHERE sender_hash=? AND category_id=?",
        (sender_hash, category_id)
    )
    con.commit()
    removed = cur.rowcount > 0
    con.close()
    return removed


def unsubscribe_all(sender_hash):
    """Returns the number of subscriptions removed."""
    con = get_db()
    cur = con.execute("DELETE FROM category_subscriptions WHERE sender_hash=?", (sender_hash,))
    con.commit()
    removed = cur.rowcount
    con.close()
    return removed


def get_subscriptions_for(sender_hash):
    con = get_db()
    rows = con.execute("""
        SELECT c.* FROM category_subscriptions s
        JOIN categories c ON c.id = s.category_id
        WHERE s.sender_hash = ?
        ORDER BY c.sort_order, c.name
    """, (sender_hash,)).fetchall()
    con.close()
    return rows


def get_all_subscriber_hashes():
    con = get_db()
    rows = con.execute("SELECT DISTINCT sender_hash FROM category_subscriptions").fetchall()
    con.close()
    return [r["sender_hash"] for r in rows]


def is_subscribed(sender_hash, category_id):
    con = get_db()
    row = con.execute(
        "SELECT 1 FROM category_subscriptions WHERE sender_hash=? AND category_id=? LIMIT 1",
        (sender_hash, category_id)
    ).fetchone()
    con.close()
    return row is not None


def web_subscribe_toggle(user, category_id, subscribe):
    """Used by categories.mu/category.mu's website subscribe/unsubscribe
    links — same validation as the LXMF SUBSCRIBE/UNSUBSCRIBE commands
    (public categories only, same rate limit/capacity), just keyed by the
    logged-in user's profile lxmf_address instead of a live LXMF sender
    hash. Returns (ok, message)."""
    address = verified_lxmf_address(user)
    if not address:
        return False, "Link your LXMF address on your profile first."
    category = get_category(category_id)
    if not category or category["visibility"] != "public":
        return False, "That category can't be subscribed to."
    if not subscribe_rate_ok(address):
        return False, "Too many changes too fast. Please wait a bit and try again."
    record_subscribe_action(address)
    if subscribe:
        if subscriptions_at_capacity():
            return False, "Subscriptions are temporarily closed — the site has reached its configured limit."
        subscribe_to_category(address, category_id)
        return True, f"Subscribed to '{category['name']}'."
    removed = unsubscribe_from_category(address, category_id)
    if removed:
        return True, f"Unsubscribed from '{category['name']}'."
    return True, f"You weren't subscribed to '{category['name']}'."


def get_subscription_counts():
    """category_id -> number of distinct subscribers, for the admin page."""
    con = get_db()
    rows = con.execute(
        "SELECT category_id, COUNT(DISTINCT sender_hash) as n FROM category_subscriptions GROUP BY category_id"
    ).fetchall()
    con.close()
    return {r["category_id"]: r["n"] for r in rows}


def get_new_articles_since(category_id, since_iso):
    con = get_db()
    rows = con.execute(
        "SELECT * FROM articles WHERE category_id=? AND status='published' AND published_at > ? "
        "ORDER BY published_at ASC",
        (category_id, since_iso)
    ).fetchall()
    con.close()
    return rows


DIGEST_SEND_HOUR_KEY      = "digest_send_hour"
DIGEST_LAST_RUN_AT_KEY    = "digest_last_run_at"
DIGEST_LAST_SENT_DATE_KEY = "digest_last_sent_date"
DIGEST_FORCE_SEND_KEY     = "digest_force_send"
DIGEST_SEND_HOUR_DEFAULT  = 8

LATEST_DEFAULT_COUNT = 5   # used when the LXMF LATEST command omits a count
LATEST_MAX_COUNT     = 20  # hard cap regardless of what a sender asks for


def get_digest_send_hour():
    try:
        hour = int(get_setting(DIGEST_SEND_HOUR_KEY, ""))
    except (ValueError, TypeError):
        return DIGEST_SEND_HOUR_DEFAULT
    return hour if 0 <= hour <= 23 else DIGEST_SEND_HOUR_DEFAULT


def set_digest_send_hour(hour):
    set_setting(DIGEST_SEND_HOUR_KEY, str(hour))


def get_digest_last_run_at():
    return get_setting(DIGEST_LAST_RUN_AT_KEY, "")


def set_digest_last_run_at(iso):
    set_setting(DIGEST_LAST_RUN_AT_KEY, iso)


def get_digest_last_sent_date():
    return get_setting(DIGEST_LAST_SENT_DATE_KEY, "")


def set_digest_last_sent_date(date_s):
    set_setting(DIGEST_LAST_SENT_DATE_KEY, date_s)


def digest_force_send_requested():
    return get_setting(DIGEST_FORCE_SEND_KEY, "0") == "1"


def set_digest_force_send(requested):
    set_setting(DIGEST_FORCE_SEND_KEY, "1" if requested else "0")


def format_article_full(category, article):
    """One article's full plain-text rendering — shared by build_digest_text()
    and the LATEST LXMF command, so the two never drift apart. No Micron
    codes: LXMF direct messages aren't rendered as Micron, unlike the .mu
    web pages (same convention as the existing BACKUP/WIPE replies)."""
    lines = [
        f"[{category['name']}] {article['title']}",
        f"By {author_display(article)} · {fmt_time(article['published_at'])}",
        "",
        article["body"],
    ]
    if article["sources"]:
        lines.append("")
        lines.append("Sources:")
        lines.append(article["sources"])
    return "\n".join(lines)


def build_digest_text(sender_hash, since_iso):
    """Combined daily-digest message for one subscriber: an overview of
    every new article across all their subscribed (necessarily public)
    categories, then each article's full text. Returns None if there is
    nothing new — callers must not send an empty digest."""
    cats = get_subscriptions_for(sender_hash)
    new_by_cat = []
    for cat in cats:
        arts = get_new_articles_since(cat["id"], since_iso)
        if arts:
            new_by_cat.append((cat, arts))

    if not new_by_cat:
        return None

    lines = [f"Daily digest — {len(cats)} subscribed categor{'y' if len(cats) == 1 else 'ies'}", ""]
    lines.append("New articles:")
    for cat, arts in new_by_cat:
        for a in arts:
            lines.append(f"  [{cat['name']}] {a['title']} — {a['teaser'] or '(no teaser)'}")
    lines.append("")
    lines.append("=" * 40)

    for cat, arts in new_by_cat:
        for a in arts:
            lines.append("")
            lines.append(format_article_full(cat, a))
            lines.append("-" * 40)

    return "\n".join(lines)


def format_latest_text(category, articles):
    """Reply text for the LATEST LXMF command — same per-article formatting
    as the digest, just for an explicit on-demand count instead of "what's
    new since last time"."""
    lines = [f"Latest {len(articles)} article(s) in '{category['name']}':"]
    for a in articles:
        lines.append("")
        lines.append(format_article_full(category, a))
        lines.append("-" * 40)
    return "\n".join(lines)


def create_category(slug, name, description, icon, color, visibility="public"):
    con = get_db()
    con.execute(
        "INSERT INTO categories(slug,name,description,icon,color,visibility) VALUES(?,?,?,?,?,?)",
        (slug, escape_micron(name), escape_micron(description), icon, color, visibility)
    )
    con.commit()
    con.close()


def update_category(cat_id, name, description, icon, color, visibility):
    con = get_db()
    con.execute(
        "UPDATE categories SET name=?, description=?, icon=?, color=?, visibility=? WHERE id=?",
        (escape_micron(name), escape_micron(description), icon, color, visibility, cat_id)
    )
    con.commit()
    con.close()


def count_all_articles_in_category(cat_id):
    """Every article in the category regardless of status (pending/scheduled/
    published/rejected/withdrawn) — unlike count_articles(), which only
    counts one status at a time. Used by delete_category() since articles
    of ANY status reference category_id and would violate the foreign key
    if left behind."""
    con = get_db()
    count = con.execute("SELECT COUNT(*) FROM articles WHERE category_id=?", (cat_id,)).fetchone()[0]
    con.close()
    return count


def delete_category(cat_id, move_articles_to=None):
    """Deletes a category. Refuses to delete the last remaining category —
    the rest of the app (submission forms, WIPE's post-wipe reseed, mirror's
    reset, etc.) assumes at least one always exists. If the category still
    has articles (any status), move_articles_to must name a different,
    existing category to reassign them to first; group access, editor
    permissions, and subscriptions tied to this category are removed
    outright since they wouldn't make sense pointing at a category that no
    longer exists. Returns (ok, message)."""
    if len(get_categories()) <= 1:
        return False, "Can't delete the last remaining category."

    article_count = count_all_articles_in_category(cat_id)
    if article_count > 0:
        if not move_articles_to or move_articles_to == cat_id:
            return False, "This category has articles — choose a different category to move them to first."
        if not get_category(move_articles_to):
            return False, "Target category not found."

    con = get_db()
    try:
        if article_count > 0:
            con.execute("UPDATE articles SET category_id=? WHERE category_id=?", (move_articles_to, cat_id))
        con.execute("DELETE FROM category_groups WHERE category_id=?", (cat_id,))
        con.execute("DELETE FROM category_permissions WHERE category_id=?", (cat_id,))
        con.execute("DELETE FROM category_subscriptions WHERE category_id=?", (cat_id,))
        con.execute("DELETE FROM categories WHERE id=?", (cat_id,))
        con.commit()
    except Exception as e:
        con.rollback()
        con.close()
        return False, f"Delete failed, nothing was changed: {e}"
    con.close()

    if article_count:
        return True, f"Category deleted and {article_count} article(s) moved."
    return True, "Category deleted."


# ─────────────────────────────────────────────
# Tags
# ─────────────────────────────────────────────
def get_or_create_tag(name):
    name = name.strip().lower()[:30]
    con = get_db()
    row = con.execute("SELECT id FROM tags WHERE name=?", (name,)).fetchone()
    if row:
        tag_id = row["id"]
    else:
        con.execute("INSERT INTO tags(name) VALUES(?)", (name,))
        tag_id = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        con.commit()
    con.close()
    return tag_id


def set_article_tags(article_id, tag_names):
    con = get_db()
    con.execute("DELETE FROM article_tags WHERE article_id=?", (article_id,))
    con.commit()
    con.close()
    for raw in tag_names:
        name = raw.strip()
        if not name:
            continue
        tag_id = get_or_create_tag(name)
        con = get_db()
        con.execute("INSERT OR IGNORE INTO article_tags(article_id,tag_id) VALUES(?,?)",
                    (article_id, tag_id))
        con.commit()
        con.close()


def get_article_tags(article_id):
    con = get_db()
    rows = con.execute(
        "SELECT t.* FROM tags t JOIN article_tags at ON at.tag_id=t.id WHERE at.article_id=? ORDER BY t.name",
        (article_id,)
    ).fetchall()
    con.close()
    return rows


def get_all_tags():
    con = get_db()
    rows = con.execute("""
        SELECT t.*, COUNT(at.article_id) as article_count
        FROM tags t LEFT JOIN article_tags at ON at.tag_id=t.id
        GROUP BY t.id ORDER BY t.name
    """).fetchall()
    con.close()
    return rows


def get_visible_tags(user):
    """Tags with at least one PUBLISHED article in a category `user` may
    see, with that visible count. get_all_tags() counts every article of
    every status and category — on the public tag cloud that revealed tags
    (and how many articles carry them) from restricted categories and from
    pending/rejected/withdrawn submissions."""
    visible_ids = {c["id"] for c in get_visible_categories(user)}
    con = get_db()
    rows = con.execute("""
        SELECT t.id, t.name, a.category_id, COUNT(*) AS n
        FROM tags t
        JOIN article_tags at ON at.tag_id=t.id
        JOIN articles a ON a.id=at.article_id
        WHERE a.status='published' AND (a.publish_at IS NULL OR a.publish_at <= ?)
        GROUP BY t.id, a.category_id
    """, (_now(),)).fetchall()
    con.close()
    tags = {}
    for r in rows:
        if r["category_id"] not in visible_ids:
            continue
        t = tags.setdefault(r["id"], {"id": r["id"], "name": r["name"], "article_count": 0})
        t["article_count"] += r["n"]
    return sorted(tags.values(), key=lambda t: t["name"])


# ─────────────────────────────────────────────
# Articles
# ─────────────────────────────────────────────
def create_article(category_id, title, teaser, body, sources, author_mode, author_name,
                    submitted_by, publish_at, tags, auto_publish):
    """auto_publish: True if the submitter has can_publish for this category
    (article goes straight to published/scheduled instead of pending)."""
    con = get_db()
    now = _now()
    if auto_publish:
        status = "scheduled" if (publish_at and publish_at > now) else "published"
        published_at = now if status == "published" else None
    else:
        status = "pending"
        published_at = None

    con.execute("""
        INSERT INTO articles
            (category_id,title,teaser,body,sources,author_mode,author_name,
             submitted_by,status,publish_at,published_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)
    """, (
        category_id, escape_micron(title)[:150], escape_micron(teaser)[:300],
        escape_micron(body), escape_micron(sources), author_mode,
        escape_micron(author_name)[:60], submitted_by, status, publish_at, published_at
    ))
    article_id = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    con.commit()
    con.close()
    set_article_tags(article_id, tags)
    return article_id


def update_article(article_id, title, teaser, body, sources, author_mode, author_name,
                    tags, editor_id):
    con = get_db()
    con.execute("""
        UPDATE articles SET title=?, teaser=?, body=?, sources=?, author_mode=?, author_name=?,
        edited_at=?, edited_by=? WHERE id=?
    """, (
        escape_micron(title)[:150], escape_micron(teaser)[:300], escape_micron(body),
        escape_micron(sources), author_mode, escape_micron(author_name)[:60],
        _now(), editor_id, article_id
    ))
    con.commit()
    con.close()
    set_article_tags(article_id, tags)


def get_article(article_id):
    con = get_db()
    row = con.execute("SELECT * FROM articles WHERE id=?", (article_id,)).fetchone()
    con.close()
    return row


def get_articles(category_id=None, status="published", limit=100, offset=0):
    con = get_db()
    q = "SELECT * FROM articles WHERE status=?"
    params = [status]
    if category_id:
        q += " AND category_id=?"
        params.append(category_id)
    if status == "published":
        q += " AND (publish_at IS NULL OR publish_at <= ?)"
        params.append(_now())
    # id DESC as a tiebreaker: published_at only has second resolution, so
    # articles published within the same second would otherwise sort in an
    # undefined order instead of true chronological (insertion) order.
    q += " ORDER BY published_at DESC, id DESC LIMIT ? OFFSET ?"
    params.append(limit)
    params.append(offset)
    rows = con.execute(q, params).fetchall()
    con.close()
    return rows


def count_articles(category_id=None, status="published"):
    """Total count matching the same filters as get_articles() — used to
    compute page counts for pagination (category.mu)."""
    con = get_db()
    q = "SELECT COUNT(*) FROM articles WHERE status=?"
    params = [status]
    if category_id:
        q += " AND category_id=?"
        params.append(category_id)
    if status == "published":
        q += " AND (publish_at IS NULL OR publish_at <= ?)"
        params.append(_now())
    count = con.execute(q, params).fetchone()[0]
    con.close()
    return count


def get_latest_articles(category_ids, limit=3):
    """Most recently published articles, restricted to the given category
    ids (so callers can pass a user's visible set)."""
    if not category_ids:
        return []
    placeholders = ",".join("?" * len(category_ids))
    con = get_db()
    rows = con.execute(f"""
        SELECT * FROM articles WHERE status='published'
        AND (publish_at IS NULL OR publish_at <= ?)
        AND category_id IN ({placeholders})
        ORDER BY published_at DESC, id DESC LIMIT ?
    """, [_now(), *category_ids, limit]).fetchall()
    con.close()
    return rows


def get_pending_articles(category_id=None):
    return get_articles(category_id=category_id, status="pending", limit=200)


def get_rejected_articles(category_id=None):
    return get_articles(category_id=category_id, status="rejected", limit=200)


def get_withdrawn_articles(category_id=None):
    return get_articles(category_id=category_id, status="withdrawn", limit=200)


def get_articles_by_tag(tag_id, limit=100):
    con = get_db()
    rows = con.execute("""
        SELECT a.* FROM articles a JOIN article_tags at ON at.article_id=a.id
        WHERE at.tag_id=? AND a.status='published' AND (a.publish_at IS NULL OR a.publish_at <= ?)
        ORDER BY a.published_at DESC LIMIT ?
    """, (tag_id, _now(), limit)).fetchall()
    con.close()
    return rows


def publish_article(article_id, reviewer_id):
    con = get_db()
    art = con.execute("SELECT publish_at FROM articles WHERE id=?", (article_id,)).fetchone()
    now = _now()
    if art and art["publish_at"] and art["publish_at"] > now:
        status = "scheduled"
        published_at = None
    else:
        status = "published"
        published_at = now
    con.execute(
        "UPDATE articles SET status=?, published_at=?, reviewed_by=?, reviewed_at=? WHERE id=?",
        (status, published_at, reviewer_id, now, article_id)
    )
    con.commit()
    con.close()


def reject_article(article_id, reviewer_id, reason):
    con = get_db()
    con.execute(
        "UPDATE articles SET status='rejected', rejection_reason=?, reviewed_by=?, reviewed_at=? WHERE id=?",
        (escape_micron(reason), reviewer_id, _now(), article_id)
    )
    con.commit()
    con.close()


def withdraw_article(article_id, user_id, reason):
    con = get_db()
    con.execute(
        "UPDATE articles SET status='withdrawn', withdrawn_reason=?, withdrawn_by=?, withdrawn_at=? WHERE id=?",
        (escape_micron(reason), user_id, _now(), article_id)
    )
    con.commit()
    con.close()


def restore_rejected_article(article_id):
    """Puts a rejected submission back into the review queue — restoring it
    doesn't auto-publish it, since it was rejected and still needs a
    reviewer's decision."""
    con = get_db()
    con.execute("""
        UPDATE articles SET status='pending', rejection_reason='', reviewed_by=NULL, reviewed_at=NULL
        WHERE id=? AND status='rejected'
    """, (article_id,))
    con.commit()
    con.close()


def restore_withdrawn_article(article_id):
    """Puts a withdrawn article straight back to published — it was already
    reviewed and public before, withdrawal only took it back down."""
    con = get_db()
    con.execute("""
        UPDATE articles SET status='published', withdrawn_reason='', withdrawn_by=NULL, withdrawn_at=NULL
        WHERE id=? AND status='withdrawn'
    """, (article_id,))
    con.commit()
    con.close()


def record_view(article_id, viewer_key):
    """Deduplicated per (article, viewer, day). Returns True if this counted as a new view."""
    today = _today()
    con = get_db()
    try:
        con.execute("INSERT INTO article_views(article_id,viewer_key,viewed_date) VALUES(?,?,?)",
                    (article_id, viewer_key, today))
        con.execute("UPDATE articles SET views = views + 1 WHERE id=?", (article_id,))
        con.commit()
        counted = True
    except sqlite3.IntegrityError:
        counted = False
    con.close()
    return counted


def set_breaking_news(article_id, user_id, headline=""):
    """Mark an article as breaking news. If MAX_BREAKING_NEWS are already active,
    the oldest active one is retired first so editors are never blocked.
    headline: short blurb shown on the homepage breaking news bar — falls
    back to the article's normal teaser wherever it's displayed if left blank."""
    con = get_db()
    now_dt = _dt_now()
    cutoff = (now_dt - timedelta(hours=BREAKING_NEWS_TTL_HOURS)).strftime("%Y-%m-%dT%H:%M:%S")
    active = con.execute("""
        SELECT id FROM articles WHERE is_breaking=1 AND breaking_set_at > ?
        ORDER BY breaking_set_at ASC
    """, (cutoff,)).fetchall()
    if len(active) >= MAX_BREAKING_NEWS:
        con.execute("UPDATE articles SET is_breaking=0, breaking_headline='' WHERE id=?", (active[0]["id"],))
    con.execute("UPDATE articles SET is_breaking=1, breaking_set_at=?, breaking_headline=? WHERE id=?",
                (_now(), escape_micron(headline)[:150], article_id))
    con.commit()
    con.close()


def unset_breaking_news(article_id):
    con = get_db()
    con.execute("UPDATE articles SET is_breaking=0, breaking_headline='' WHERE id=?", (article_id,))
    con.commit()
    con.close()


def get_active_breaking_news():
    cutoff = (_dt_now() - timedelta(hours=BREAKING_NEWS_TTL_HOURS)).strftime("%Y-%m-%dT%H:%M:%S")
    con = get_db()
    rows = con.execute("""
        SELECT * FROM articles WHERE is_breaking=1 AND breaking_set_at > ?
        AND status='published' ORDER BY breaking_set_at DESC LIMIT ?
    """, (cutoff, MAX_BREAKING_NEWS)).fetchall()
    con.close()
    return rows


def set_pinned(article_id, pinned_until):
    con = get_db()
    con.execute("UPDATE articles SET pinned_until=? WHERE id=?", (pinned_until, article_id))
    con.commit()
    con.close()


def get_pinned_articles():
    con = get_db()
    rows = con.execute("""
        SELECT * FROM articles WHERE pinned_until IS NOT NULL AND pinned_until > ?
        AND status='published' ORDER BY pinned_until DESC
    """, (_now(),)).fetchall()
    con.close()
    return rows


# ─────────────────────────────────────────────
# Editor applications
# ─────────────────────────────────────────────
def create_application(user_id, category_id, message):
    con = get_db()
    con.execute(
        "INSERT INTO editor_applications(user_id,category_id,message) VALUES(?,?,?)",
        (user_id, category_id, escape_micron(message)[:300])
    )
    con.commit()
    con.close()


def has_pending_application(user_id, category_id):
    con = get_db()
    row = con.execute(
        "SELECT 1 FROM editor_applications WHERE user_id=? AND category_id=? AND status='pending'",
        (user_id, category_id)
    ).fetchone()
    con.close()
    return row is not None


def get_applications(category_id=None, status="pending"):
    con = get_db()
    q = "SELECT * FROM editor_applications WHERE status=?"
    params = [status]
    if category_id:
        q += " AND category_id=?"
        params.append(category_id)
    q += " ORDER BY created_at"
    rows = con.execute(q, params).fetchall()
    con.close()
    return rows


def get_application(app_id):
    con = get_db()
    row = con.execute("SELECT * FROM editor_applications WHERE id=?", (app_id,)).fetchone()
    con.close()
    return row


def approve_application(app_id, reviewer_id):
    """Approving grants can_write for that category and closes the application."""
    con = get_db()
    row = con.execute(
        "SELECT user_id, category_id FROM editor_applications WHERE id=? AND status='pending'",
        (app_id,)
    ).fetchone()
    if not row:
        con.close()
        return False
    con.execute(
        "UPDATE editor_applications SET status='approved', reviewed_by=?, reviewed_at=? WHERE id=?",
        (reviewer_id, _now(), app_id)
    )
    con.commit()
    con.close()
    cp = get_cat_perm(row["user_id"], row["category_id"])
    set_cat_perm(
        row["user_id"], row["category_id"], 1,
        cp["can_publish"] if cp else 0, cp["can_edit_own"] if cp else 1,
        cp["can_edit_others"] if cp else 0, cp["can_delete"] if cp else 0,
        cp["can_breaking_news"] if cp else 0, cp["can_approve_editors"] if cp else 0,
        cp["can_moderate_comments"] if cp else 0
    )
    return True


def reject_application(app_id, reviewer_id):
    con = get_db()
    cur = con.execute(
        "UPDATE editor_applications SET status='rejected', reviewed_by=?, reviewed_at=? "
        "WHERE id=? AND status='pending'",
        (reviewer_id, _now(), app_id)
    )
    con.commit()
    changed = cur.rowcount > 0
    con.close()
    return changed


# ─────────────────────────────────────────────
# Comments & Voting
# ─────────────────────────────────────────────
def create_comment(article_id, parent_id, user_id, body):
    con = get_db()
    con.execute(
        "INSERT INTO comments(article_id,parent_id,user_id,body) VALUES(?,?,?,?)",
        (article_id, parent_id, user_id, escape_micron(body)[:500])
    )
    comment_id = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    con.commit()
    con.close()
    return comment_id


def get_comment(comment_id):
    con = get_db()
    row = con.execute("SELECT * FROM comments WHERE id=?", (comment_id,)).fetchone()
    con.close()
    return row


def get_comments_for_article(article_id):
    """Flat list ordered by creation time — caller builds the reply tree from parent_id."""
    con = get_db()
    rows = con.execute(
        "SELECT * FROM comments WHERE article_id=? ORDER BY created_at", (article_id,)
    ).fetchall()
    con.close()
    return rows


def get_comment_score(comment_id):
    con = get_db()
    row = con.execute("SELECT score FROM comments WHERE id=?", (comment_id,)).fetchone()
    if row and row["score"] is not None:
        con.close()
        return row["score"]
    row = con.execute(
        "SELECT COALESCE(SUM(value),0) as s FROM comment_votes WHERE comment_id=?", (comment_id,)
    ).fetchone()
    con.close()
    return row["s"]


def comment_author_display(comment):
    """Mirrored comments carry a denormalized author_name (no real local
    account to look up); everything else falls back to the normal
    username/editor_title lookup, same as author_display() for articles."""
    if comment["author_name"]:
        return comment["author_name"]
    u = get_user_by_id(comment["user_id"])
    return u["editor_title"] if (u and u["editor_title"]) else (u["username"] if u else "?")


def get_user_vote(comment_id, user_id):
    con = get_db()
    row = con.execute(
        "SELECT value FROM comment_votes WHERE comment_id=? AND user_id=?", (comment_id, user_id)
    ).fetchone()
    con.close()
    return row["value"] if row else 0


def vote_comment(comment_id, user_id, value):
    """value is +1 or -1. Casting the same vote again removes it (toggle off);
    casting the opposite vote flips it."""
    con = get_db()
    current = con.execute(
        "SELECT value FROM comment_votes WHERE comment_id=? AND user_id=?", (comment_id, user_id)
    ).fetchone()
    if current and current["value"] == value:
        con.execute("DELETE FROM comment_votes WHERE comment_id=? AND user_id=?", (comment_id, user_id))
    else:
        con.execute("""
            INSERT INTO comment_votes(comment_id,user_id,value) VALUES(?,?,?)
            ON CONFLICT(comment_id,user_id) DO UPDATE SET value=excluded.value
        """, (comment_id, user_id, value))
    con.commit()
    con.close()


def delete_comment(comment_id):
    """Soft delete — the row (and thread position) stays, body is replaced on render."""
    con = get_db()
    con.execute("UPDATE comments SET is_deleted=1 WHERE id=?", (comment_id,))
    con.commit()
    con.close()


def get_recent_comments(category_id, limit=50):
    """For moderation: recent non-deleted comments on articles within this category."""
    con = get_db()
    rows = con.execute("""
        SELECT c.*, a.title as article_title FROM comments c
        JOIN articles a ON a.id = c.article_id
        WHERE a.category_id=? AND c.is_deleted=0
        ORDER BY c.created_at DESC LIMIT ?
    """, (category_id, limit)).fetchall()
    con.close()
    return rows


# ─────────────────────────────────────────────
# Reading Lists
# ─────────────────────────────────────────────
def create_list(user_id, name):
    con = get_db()
    con.execute("INSERT INTO lists(user_id,name) VALUES(?,?)", (user_id, escape_micron(name)[:60]))
    list_id = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    con.commit()
    con.close()
    return list_id


def get_user_lists(user_id):
    con = get_db()
    rows = con.execute("SELECT * FROM lists WHERE user_id=? ORDER BY created_at DESC", (user_id,)).fetchall()
    con.close()
    return rows


def get_list(list_id):
    con = get_db()
    row = con.execute("SELECT * FROM lists WHERE id=?", (list_id,)).fetchone()
    con.close()
    return row


def delete_list(list_id):
    con = get_db()
    con.execute("DELETE FROM list_items WHERE list_id=?", (list_id,))
    con.execute("DELETE FROM lists WHERE id=?", (list_id,))
    con.commit()
    con.close()


def add_to_list(list_id, article_id):
    con = get_db()
    con.execute("INSERT OR IGNORE INTO list_items(list_id,article_id) VALUES(?,?)", (list_id, article_id))
    con.commit()
    con.close()


def remove_from_list(list_id, article_id):
    con = get_db()
    con.execute("DELETE FROM list_items WHERE list_id=? AND article_id=?", (list_id, article_id))
    con.commit()
    con.close()


def get_list_items(list_id):
    con = get_db()
    rows = con.execute("""
        SELECT a.* FROM articles a JOIN list_items li ON li.article_id=a.id
        WHERE li.list_id=? ORDER BY li.added_at DESC
    """, (list_id,)).fetchall()
    con.close()
    return rows


def is_in_list(list_id, article_id):
    con = get_db()
    row = con.execute(
        "SELECT 1 FROM list_items WHERE list_id=? AND article_id=?", (list_id, article_id)
    ).fetchone()
    con.close()
    return row is not None


# ─────────────────────────────────────────────
# Search
# ─────────────────────────────────────────────
def search_articles(user, query, limit=50):
    query = query.strip()
    if not query:
        return []
    visible_ids = {c["id"] for c in get_visible_categories(user)}
    if not visible_ids:
        return []
    # % and _ in the query are literal characters, not LIKE wildcards
    # ("100%" used to match everything starting with "100"); and the query
    # gets the same backtick replacement stored text got when it was saved.
    q = escape_micron(query).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    like = f"%{q}%"
    con = get_db()
    placeholders = ",".join("?" * len(visible_ids))
    rows = con.execute(f"""
        SELECT DISTINCT a.* FROM articles a
        LEFT JOIN article_tags at ON at.article_id=a.id
        LEFT JOIN tags t ON t.id=at.tag_id
        WHERE a.status='published' AND (a.publish_at IS NULL OR a.publish_at <= ?)
        AND a.category_id IN ({placeholders})
        AND (a.title LIKE ? ESCAPE '\\' OR a.body LIKE ? ESCAPE '\\' OR t.name LIKE ? ESCAPE '\\')
        ORDER BY a.published_at DESC LIMIT ?
    """, [_now(), *visible_ids, like, like, like, limit]).fetchall()
    con.close()
    return rows


# ─────────────────────────────────────────────
# LXMF submission log (admin/lxmf_submissions.mu)
# ─────────────────────────────────────────────
def log_lxmf_submission(sender_hash, matched_user_id, category_text, title,
                         outcome, reason="", article_id=None):
    con = get_db()
    con.execute(
        "INSERT INTO lxmf_submissions"
        "(sender_hash,matched_user_id,category_text,title,outcome,reason,article_id)"
        " VALUES(?,?,?,?,?,?,?)",
        (sender_hash, matched_user_id, category_text[:100], title[:150],
         outcome, reason[:200], article_id)
    )
    con.commit()
    con.close()


def get_lxmf_submissions(limit=50):
    con = get_db()
    rows = con.execute(
        "SELECT * FROM lxmf_submissions ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    con.close()
    return rows


# ─────────────────────────────────────────────
# Backup / Restore (admin/backup.mu)
# ─────────────────────────────────────────────
# sessions and login_failures are deliberately excluded — ephemeral/security
# state, no value in a backup. article_views is excluded too — it can grow
# very large, is low-value (the aggregate views count on each article is a
# normal column and survives fine), and its raw rows are effectively a log
# of who viewed what, which isn't something a backup file should carry.
# Deliberately content-only — no "users", and no table that ties an
# individual person/address to an action (user_permissions, user_groups,
# category_permissions, comment_votes, editor_applications, lists/list_items,
# lxmf_submissions, category_subscriptions). The backup file is written
# under files_path, the node's PUBLIC download directory — anything in here
# is effectively published to anyone who finds the link. A restore rebuilds
# the public content (categories/articles/comments/tags); accounts,
# permissions, and connection data have to be set up fresh afterward,
# exactly like the post-WIPE recovery path already requires.
BACKUP_TABLES = [
    "categories", "category_groups", "groups", "tags",
    "articles", "article_tags", "comments", "settings",
]

# Settings keys that are secrets (password hashes/salts, or a plaintext
# credential in mirror_origin_pw's case) — never included in a backup,
# regardless of which table list above they'd otherwise fall under.
SENSITIVE_SETTINGS_KEYS = {
    LXMF_PUBLISH_PW_HASH_KEY, LXMF_PUBLISH_PW_SALT_KEY,
    WIPE_PW1_HASH_KEY, WIPE_PW1_SALT_KEY,
    WIPE_PW2_HASH_KEY, WIPE_PW2_SALT_KEY,
    MIRROR_EXPORT_PW_HASH_KEY, MIRROR_EXPORT_PW_SALT_KEY,
    MIRROR_ORIGIN_PW_KEY,
}

# Settings that aren't secrets but are security- or connection-state:
# whether the emergency wipe is armed (and a pending wipe request), the
# mirror origin/export configuration (which node is linked to which), the
# bot's own LXMF address, and digest bookkeeping. A backup file sits in the
# node's public download directory, so none of this belongs in it; and on
# restore, the live values of these keys are kept rather than overwritten
# by whatever the file says.
BACKUP_EXCLUDED_SETTING_PREFIXES = ("wipe_", "mirror_", "lxmf_", "digest_last_", "digest_force", "schema_")


def _backup_excludes_setting(key):
    return key in SENSITIVE_SETTINGS_KEYS or str(key).startswith(BACKUP_EXCLUDED_SETTING_PREFIXES)


def build_backup_data():
    """Content-only snapshot (see BACKUP_TABLES) as a dict. Shared by the
    web export (written to a file) and the LXMF BACKUP command (sent as
    message text, never written to disk)."""
    con = get_db()
    data = {}
    for table in BACKUP_TABLES:
        rows = [dict(r) for r in con.execute(f"SELECT * FROM {table}").fetchall()]
        if table == "settings":
            rows = [r for r in rows if not _backup_excludes_setting(r["key"])]
        data[table] = rows
    con.close()
    return data


def build_backup_json():
    return json.dumps(build_backup_data(), indent=2)


def backup_filename_is_guessable(filename):
    """Backups made before the random suffix was added are named only by
    their creation second (nomadnews_backup_YYYYMMDD_HHMMSS.json) — anyone
    can enumerate those in the public download directory."""
    return re.fullmatch(r"nomadnews_backup_\d{8}_\d{6}\.json", filename or "") is not None


def export_backup():
    """Dump content-only tables (see BACKUP_TABLES) to a JSON file under
    files_path and return its filename. No accounts, permissions, or
    connection data (subscriptions, LXMF submission senders, reading lists,
    vote records, mirror/wipe configuration) are ever included.

    files_path is the node's PUBLIC file-download directory and the file
    DOES contain non-public content (restricted categories, pending/
    rejected/withdrawn articles), so the filename carries 128 random bits:
    the download link works only for someone who was shown it on the
    backup page, it can't be enumerated or guessed from the creation time.

    Restored onto a fresh install, it needs a fresh admin login (see
    create_admin.py), fresh editor grants, and fresh LXMF/wipe/mirror
    passwords, same disaster-recovery pattern as the post-WIPE recovery
    path; restored onto the same install, those are kept (import_backup())."""
    os.makedirs(files_path, exist_ok=True)
    data = build_backup_data()
    filename = (f"nomadnews_backup_{_dt_now().strftime('%Y%m%d_%H%M%S')}_"
                f"{secrets.token_hex(16)}.json")
    with open(os.path.join(files_path, filename), "w") as f:
        json.dump(data, f, indent=2)
    return filename


def get_articles_text_backup():
    """Dump of every article with status published/pending/rejected (not
    withdrawn), as a JSON string — used by the WIPE command's message-1
    confirmation. Deliberately in-memory/text only, not written to
    files_path: this backup exists purely so the operator has an off-site
    copy in their own LXMF message history, not as another file on the
    server that would itself need wiping later."""
    con = get_db()
    rows = con.execute(
        "SELECT * FROM articles WHERE status IN ('published','pending','rejected') "
        "ORDER BY created_at ASC"
    ).fetchall()
    con.close()
    return json.dumps([dict(r) for r in rows], indent=2)


def list_backup_files():
    os.makedirs(files_path, exist_ok=True)
    return sorted(
        (f for f in os.listdir(files_path) if f.endswith(".json")),
        reverse=True
    )


def delete_backup_file(filename):
    path = os.path.join(files_path, os.path.basename(filename))
    if os.path.isfile(path):
        os.remove(path)


def import_backup(filename):
    """Replaces the full contents of every BACKUP_TABLES table with what's
    in the given file (must already exist in files_path — there is no file
    upload in Micron, so the admin has to place the file there themselves,
    e.g. by re-using a previous export or copying one in over shell access).
    Since BACKUP_TABLES is content-only, this never touches accounts,
    permissions, or connection data — articles/comments will show
    "Unknown"/"?" authorship where the original account no longer exists
    locally (author_display()/comment_author_display() already degrade to
    that), and any restricted category's group access needs to be
    reconfigured from scratch. Returns (ok, message)."""
    path = os.path.join(files_path, os.path.basename(filename))
    if not os.path.isfile(path):
        return False, "File not found."
    try:
        with open(path) as f:
            data = json.load(f)
    except Exception as e:
        return False, f"Invalid backup file: {e}"

    if not isinstance(data, dict):
        return False, "Invalid backup file: top level is not an object."

    con = get_db()
    total = 0
    try:
        con.execute("PRAGMA foreign_keys=OFF")
        for table in reversed(BACKUP_TABLES):
            if table == "settings":
                # Secrets and security/connection state (wipe passwords and
                # arming, LXMF publish password, mirror config) are never in
                # a backup, so they must also survive a restore untouched —
                # previously a restore silently deleted them, disarming the
                # emergency wipe without any notice.
                for r in con.execute("SELECT key FROM settings").fetchall():
                    if not _backup_excludes_setting(r["key"]):
                        con.execute("DELETE FROM settings WHERE key=?", (r["key"],))
            else:
                con.execute(f"DELETE FROM {table}")
        for table in BACKUP_TABLES:
            rows = data.get(table, [])
            if table == "settings" and isinstance(rows, list):
                rows = [r for r in rows
                        if isinstance(r, dict) and not _backup_excludes_setting(r.get("key", ""))]
            total += _insert_rows(con, table, rows)
        con.commit()
    except Exception as e:
        con.rollback()
        con.close()
        return False, f"Import failed, nothing was changed: {e}"
    con.close()
    return True, f"Imported {total} rows across {len(BACKUP_TABLES)} tables."


# Every table in the schema — unlike BACKUP_TABLES (which deliberately
# excludes ephemeral/security state so a *restore* doesn't resurrect stale
# sessions or lockouts), a wipe has to remove literally everything,
# including sessions/login_failures/action_log/lxmf_submissions/
# wipe_attempts and article_views — those are exactly the "connection
# data" this feature exists to destroy.
WIPE_ALL_TABLES = [
    "users", "user_permissions", "groups", "user_groups", "categories",
    "category_groups", "category_permissions", "tags", "articles",
    "article_tags", "article_views", "comments", "comment_votes",
    "editor_applications", "lists", "list_items", "sessions", "settings",
    "login_failures", "action_log", "lxmf_submissions", "wipe_attempts",
    "category_subscriptions",
]


def secure_delete_file(path):
    """Best-effort secure delete: overwrite with zero bytes and fsync before
    unlinking. Meaningfully better than a plain unlink on classic spinning-
    disk filesystems, but NOT a forensic guarantee — SSDs and flash storage
    with wear-leveling can retain the original physical cells no matter what
    gets written afterward, since the drive's firmware silently remaps
    writes elsewhere. Full-disk encryption is the only real defense against
    that; this is defense in depth on top of it, not a substitute for it."""
    try:
        size = os.path.getsize(path)
        with open(path, "r+b") as f:
            f.write(b"\x00" * size)
            f.flush()
            os.fsync(f.fileno())
    except Exception:
        pass
    try:
        os.remove(path)
    except Exception:
        pass


def _checkpoint_truncate_wal(con, attempts=20, delay=0.25):
    """PRAGMA wal_checkpoint(TRUNCATE) until it reports success (busy=0).
    Returns True when the WAL file was checkpointed and truncated."""
    import time
    for _ in range(attempts):
        try:
            busy, _log, _done = con.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        except sqlite3.OperationalError:
            busy = 1
        if busy == 0:
            return True
        time.sleep(delay)
    return False


def perform_full_wipe(notice_text):
    """Irreversibly destroys every row in every table and every file under
    files_path, then recreates the bare minimum needed for the site to
    still load: one system pseudo-account (empty pw_hash/pw_salt — can
    never log in, same convention as LXMF_FALLBACK_USERNAME — so it does
    NOT count as "an admin account" existing), one minimal category, and
    one published breaking-news article containing notice_text. See
    lxmf_bot.py for the two-password LXMF flow that leads here, and
    admin/wipe_settings.mu for where the passwords are set/enabled.

    Returns (ok, message)."""
    notice_text = escape_micron((notice_text or "").strip())[:2000]

    try:
        os.makedirs(files_path, exist_ok=True)
        for fname in os.listdir(files_path):
            fpath = os.path.join(files_path, fname)
            if os.path.isfile(fpath):
                secure_delete_file(fpath)
    except Exception as e:
        return False, f"Could not clear files_path before wipe: {e}"

    con = get_db()
    try:
        con.execute("PRAGMA secure_delete=ON")
        con.execute("PRAGMA foreign_keys=OFF")
        for table in WIPE_ALL_TABLES:
            con.execute(f"DELETE FROM {table}")
        con.commit()
        con.execute("VACUUM")

        con.execute(
            "INSERT INTO users(username,pw_hash,pw_salt,display_name) VALUES(?,?,?,?)",
            ("system", "", "", "")
        )
        system_uid = con.execute("SELECT last_insert_rowid()").fetchone()[0]

        con.execute(
            "INSERT INTO categories(slug,name,description,icon,color,sort_order) VALUES(?,?,?,?,?,?)",
            ("notice", "Notice", "", "!", "f55", 1)
        )
        cat_id = con.execute("SELECT last_insert_rowid()").fetchone()[0]

        now = _now()
        con.execute("""
            INSERT INTO articles
                (category_id,title,teaser,body,sources,author_mode,author_name,
                 submitted_by,status,published_at,is_breaking,breaking_set_at,
                 breaking_headline,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            cat_id, "Node Wiped", "", notice_text, "", "self", "",
            system_uid, "published", now, 1, now,
            notice_text[:150], now
        ))
        con.commit()
        # The database runs in WAL mode. When the last connection closes,
        # SQLite folds the WAL back in and deletes it — but on a live node
        # another process (the LXMF bot, a concurrent page request) usually
        # still has the database open, and then every page the deletes and
        # VACUUM touched stays readable in news.db-wal (tested: thousands of
        # copies of wiped article text). A TRUNCATE checkpoint copies the
        # WAL into the (already scrubbed) main file and cuts the WAL to zero
        # bytes; it has to wait for readers, hence the retries.
        if not _checkpoint_truncate_wal(con):
            return True, ("Wipe complete, but the database write-ahead log could not be "
                          "truncated (busy) — stop nomadNews and the LXMF bot so SQLite can "
                          "clear it.")
        return True, "Wipe complete."
    except Exception as e:
        try:
            con.rollback()
        except Exception:
            pass
        return False, f"Wipe failed partway through: {e}"
    finally:
        con.close()


# ─────────────────────────────────────────────
# Settings
# ─────────────────────────────────────────────
def get_setting(key, default=""):
    con = get_db()
    row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    con.close()
    return row["value"] if row else default


def set_setting(key, value):
    con = get_db()
    con.execute("INSERT OR REPLACE INTO settings (key,value) VALUES (?,?)", (key, value))
    con.commit()
    con.close()


# ─────────────────────────────────────────────
# Misc helpers
# ─────────────────────────────────────────────
def safe_int(value, default=0):
    """int(value) that never raises — malformed/malicious request params
    (e.g. var_id=abc, var_id=1;DROP...) fall back to `default` instead of
    crashing the whole page with an unhandled ValueError."""
    try:
        return int(str(value).strip())
    except (ValueError, TypeError):
        return default


def escape_micron(text):
    """Neutralize Micron's control character so user-submitted text can't
    inject formatting, colors, or fake links into the rendered page.
    Applied when content is SAVED. It is not enough on its own (see the
    output helpers below) and older/imported/mirrored rows may predate it,
    so every place that PRINTS user text also goes through mu*()."""
    if text is None:
        return ""
    return text.replace("`", "'")


# ─────────────────────────────────────────────
# Micron output escaping
# ─────────────────────────────────────────────
# Verified against NomadNet's MicronParser (tests/micron_render.py renders
# pages with the real parser):
#   * in running text only ` and \ are special: ` starts a command, \
#     escapes the next character (so "C:\path" lost its backslash);
#   * at the START of a line, # hides the whole line (comment), - replaces
#     it with a divider, > makes it a heading, < resets the section depth;
#     a leading \ cancels all of these;
#   * a link label ends at the first ] — no escape possible there;
#   * a form field's prefilled value ends at the first > and can't span
#     lines — no escape possible there either.
# One helper per context; every printed piece of user text goes through
# the one that matches where it is printed.
LINE_START_SPECIALS = ("#", ">", "<", "-")
FIELD_GT = "\u203a"        # › stands in for > inside a prefilled form field
FIELD_NEWLINE = "\u23ce"   # ⏎ stands in for a line break inside one


def _mu_escape(text):
    return str(text).replace("\\", "\\\\").replace("`", "\\`")


def mu(text):
    """User text for ONE line of running text (also safe right after a
    heading's > markers or at the very start of a line). Line breaks
    become spaces."""
    if text is None:
        return ""
    s = _mu_escape(str(text).replace("\r", "").replace("\n", " "))
    if s.startswith(LINE_START_SPECIALS):
        s = "\\" + s
    return s


def mu_block(text):
    """Multi-line user text (article body, comment, bio, ...): every line
    escaped and guarded so none can turn into a comment, divider, heading
    or depth reset. Returns one string with \\n line breaks."""
    if text is None:
        return ""
    out = []
    for line in str(text).replace("\r", "").split("\n"):
        s = _mu_escape(line)
        if s.startswith(LINE_START_SPECIALS):
            s = "\\" + s
        out.append(s)
    return "\n".join(out)


def mu_lines(text):
    """mu_block() as a list, for callers that print line by line."""
    return mu_block(text).split("\n")


def mu_label(text):
    """User text inside a link label `[LABEL`url]: the label ends at the
    first ] and is shown verbatim (no \\-escapes), so brackets become
    parentheses — a ] in a title used to cut the link short and print the
    rest of it, session token included, as plain text."""
    if text is None:
        return ""
    return (str(text).replace("`", "'").replace("]", ")").replace("[", "(")
            .replace("\r", "").replace("\n", " "))


def mu_field(text):
    """Value for a prefilled form field `<N|name`VALUE>. The value ends at
    the first > and must stay on one line, so > and line breaks are stood
    in for by › and ⏎ — form_text() turns them back when the form is saved.
    Before, a > silently truncated the value (saved truncated) and a line
    break broke the field entirely (article with paragraphs uneditable)."""
    if text is None:
        return ""
    return (str(text).replace("`", "'").replace(">", FIELD_GT)
            .replace("\r", "").replace("\n", FIELD_NEWLINE))


def form_text(raw, multiline=False):
    """Reverse of mu_field() for a submitted form value: › back to >, and
    ⏎ back to a line break (multiline fields) or a space (single-line)."""
    s = (raw or "").replace(FIELD_GT, ">")
    return s.replace(FIELD_NEWLINE, "\n" if multiline else " ")


def mirror_banner():
    """Shown at the top of every page (via nav_bar()) while this site is
    configured as a mirror — makes it unmistakable to any visitor that
    they're looking at a read-only copy, not the original."""
    origin = get_setting(MIRROR_ORIGIN_ADDRESS_KEY, "")
    origin_name = get_setting(MIRROR_ORIGIN_SITE_NAME_KEY, "") or "another nomadNews site"
    last_sync = get_setting(MIRROR_LAST_SYNC_AT_KEY, "")
    last_sync_s = fmt_time(last_sync) if last_sync else "never yet"
    # origin_name comes straight from the origin's sync payload
    lines = [f"`Ff55MIRROR`f — read-only copy of `!{mu(origin_name)}`! ({lxmf_link(origin)})"]
    lines.append(f"`F777Last synced: {last_sync_s}`f")
    lines.append("-")
    return "\n".join(lines)


def nav_bar(user, token="", back_url=None):
    # Line 1: always visible, regardless of login state.
    # Line 2: only rendered when logged in — everything that only becomes
    # available after login lives here, so the always-available links don't
    # shift around depending on whether you're signed in.
    is_mirror = mirror_is_enabled()
    lines = []
    if is_mirror:
        lines.append(mirror_banner())
    lines.append("-")

    line1 = []
    line1.append(f"`[News`{page_path}/index.mu`session={token}]")
    line1.append(f"`[Categories`{page_path}/categories.mu`session={token}]")
    line1.append(f"`[Tags`{page_path}/tags.mu`session={token}]")
    line1.append(f"`[Search`{page_path}/search.mu`session={token}]")
    line1.append(f"`[Editors`{page_path}/editors.mu`session={token}]")
    line1.append(f"`[About`{page_path}/about.mu`session={token}]")
    if not user and not is_mirror:
        line1.append(f"`[Login`{page_path}/login.mu]")
        line1.append(f"`[Register`{page_path}/register.mu]")
    elif not user:
        # Mirror mode: login stays reachable (an existing admin still needs
        # it — see login.mu), but it's not advertised to ordinary visitors
        # since there's nothing for a regular account to do here.
        line1.append(f"`[Admin Login`{page_path}/login.mu]")
    if back_url:
        line1.append(f"`[<- Back`{back_url}]")
    line1.append(f"`Fca4`[← Node Home`{node_homepage}]`f")
    lines.append("  ".join(line1))

    if user:
        line2 = []
        if is_editor_anywhere(user) and not is_mirror:
            line2.append(f"`[Write`{page_path}/write_article.mu`session={token}]")
        if can_submit_article(user) and not is_mirror:
            line2.append(f"`[Submit Article`{page_path}/submit_article.mu`session={token}]")
        if is_editor_anywhere(user) and not is_mirror:
            line2.append(f"`[Review Queue`{page_path}/review_queue.mu`session={token}]")
        if can_moderate_anywhere(user) and not is_mirror:
            line2.append(f"`[Moderate Comments`{page_path}/moderate_comments.mu`session={token}]")
        line2.append(f"`[My Lists`{page_path}/my_lists.mu`session={token}]")
        line2.append(f"`[Profile`{page_path}/profile.mu`uid={user['id']}|session={token}]")
        if user["is_admin"]:
            line2.append(f"`F1a6`[Admin`{page_path}/admin/admin.mu`session={token}]`f")
        elif can_manage_backup(user):
            line2.append(f"`[Backup`{page_path}/admin/backup.mu`session={token}]")
        line2.append(f"`[Logout`{page_path}/logout.mu`session={token}]")
        lines.append("  ".join(line2))

    lines.append("-")
    return "\n".join(lines)


def fmt_time(ts):
    if not ts:
        return ""
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"):
        try:
            dt = datetime.strptime(ts[:16], fmt)
            return dt.strftime("%d-%m-%Y %H:%M")
        except ValueError:
            continue
    return ts[:16]


def parse_dt_field(s):
    """Parse a user-entered 'YYYY-MM-DD HH:MM' string into ISO format, or None
    if blank/invalid (invalid input is silently treated as 'no schedule')."""
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%dT%H:%M:%S")
        except ValueError:
            continue
    return None


NEW_ARTICLE_HOURS = 6


def is_recent(timestamp, hours=NEW_ARTICLE_HOURS):
    """True if the ISO timestamp is within the last `hours` — used for the
    'NEU' marker on freshly published articles."""
    if not timestamp:
        return False
    try:
        ts = datetime.strptime(timestamp[:19], "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return False
    return (_dt_now() - ts) < timedelta(hours=hours)


def new_badge(timestamp):
    return " `Ffd4[NEU]`f" if is_recent(timestamp) else ""


def fmt_date(ts):
    if not ts:
        return ""
    try:
        return datetime.strptime(ts[:10], "%Y-%m-%d").strftime("%d-%m-%Y")
    except Exception:
        return ts[:10]


def author_display(article):
    """Byline text for an article: custom name, or the submitter's username/editor_title."""
    if article["author_mode"] == "other" and article["author_name"]:
        return article["author_name"]
    u = get_user_by_id(article["submitted_by"])
    if not u:
        return "Unknown"
    return u["editor_title"] if u["editor_title"] else u["username"]


def profile_link(username, user_id, token=""):
    return f"`[{mu_label(username)}`{page_path}/profile.mu`uid={user_id}|session={token}]"


def safe_color(color, default="777"):
    """A 3-digit hex colour for `F/`B, else `default` — the colour is
    spliced straight into a Micron command."""
    color = str(color or "")
    return color if re.fullmatch(r"[0-9a-fA-F]{3}", color) else default


def category_badge(category):
    return f"`F{safe_color(category['color'])}{mu(category['icon'])} {mu(category['name'])}`f"


def breaking_badge(text="BREAKING NEWS"):
    """Yellow background, black text — matches how breaking news is styled
    everywhere it appears (article page, homepage, category listing)."""
    return f"`Bff0`F000{text}`b`f"


def lxmf_link(address):
    """Returns a clickable LXMF address link (only for a valid 32-hex
    address; anything else is shown as escaped text, never as a link)."""
    if not address:
        return ""
    norm = normalize_lxmf_address(address)
    if not norm:
        return mu(address)
    return f"`[{norm}`lxmf://{norm}]"


# Status messages are plain text; several include user data (list names,
# usernames, exception text), so they are always escaped here.
def error(msg):
    print(f"`Ff55{mu(msg)}`f")


def success(msg):
    print(f"`F1a6{mu(msg)}`f")


def notice(msg):
    print(f"`F4af{mu(msg)}`f")


def require_login(token):
    """Return user or print error message and exit."""
    user = get_session_user(token)
    if not user:
        error("Not logged in.")
        print(f"`[-> Login`{page_path}/login.mu]")
        exit()
    return user


def require_admin(token):
    user = require_login(token)
    if not user["is_admin"]:
        error("Access denied.")
        exit()
    return user


def require_backup_access(token):
    """Admins, or users explicitly granted can_manage_backup."""
    user = require_login(token)
    if not user["is_admin"] and not can_manage_backup(user):
        error("Access denied.")
        exit()
    return user


def print_header(subtitle=None):
    """Unified page header: site name + description, centered."""
    print("`c")
    print(f"`!`F0af{mu(site_name)}`!`f")
    print(f"`F777{mu(site_description)}`f")
    if subtitle:
        print(f"`F555{mu(subtitle)}`f")
    print("`a")
    print("")


def print_footer():
    """Footer with suite notice."""
    print("-")
    print("`F444Off-Grid Community Suite · NomadNet`f")


# ─────────────────────────────────────────────
# Internal Helpers
# ─────────────────────────────────────────────
def _now():
    return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")


def _dt_now():
    return datetime.utcnow()


def _today():
    return datetime.utcnow().strftime("%Y-%m-%d")


# ─────────────────────────────────────────────
# Init on import
# ─────────────────────────────────────────────
init_db()
cleanup()

# Site name/description are admin-editable (admin/site_settings.mu) and stored
# in the settings table; the constants above only supply the first-run default.
# This re-read happens on every request since each .mu page is a fresh process
# (same execution model as the rest of the suite), so a change takes effect
# immediately with no caching/staleness concern.
site_name        = get_setting("site_name", site_name)
site_description = get_setting("site_description", site_description)
