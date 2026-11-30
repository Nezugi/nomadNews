#!/usr/bin/env python3
# nomadNews · lxmf_bot.py
# Standalone LXMF listener — submit an article for review, or publish one
# directly with a password, by sending a message to this app's LXMF
# address. This is the one part of nomadNews that is NOT a stateless .mu
# CGI page: LXMF delivery requires an actively-listening process, so this
# script has to keep running (recommended: inside tmux/screen).
#
# Run it:
#   cd <this directory>
#   python3 lxmf_bot.py
#
# It attaches to the Reticulum instance nomadnet is already running
# (~/.reticulum/config has share_instance = Yes), so it does not open its
# own network interfaces.
#
# Message format (fields separated by "/-/"):
#   Submit for review:  Category/-/Title/-/Article text/-/Sources
#   Publish directly:   Password/-/Category/-/Title/-/Article text/-/Sources
#   Request a backup:   BACKUP
#   Emergency wipe:      WIPE/-/<password 1>              (step 1)
#                         WIPE/-/<password 2>/-/<notice>   (step 2, same sender, within 15 min)
#   Mirror export:       MIRROR_EXPORT/-/<password>        (see below)
#   Latest articles:     LATEST/-/<category>  or  LATEST/-/<category>/-/<count>
#   Subscribe:           SUBSCRIBE/-/<category>
#   Unsubscribe:         UNSUBSCRIBE/-/<category>  or  UNSUBSCRIBE (all)
#   List subscriptions:  SUBSCRIPTIONS
#   Command list:        HELP  (deliberately omits BACKUP/WIPE/MIRROR_EXPORT)
#
# The publish password is set in the admin panel
# (:/page/news/admin/lxmf_submissions.mu). Anyone who knows it can publish
# straight to any category with no editor review — treat it like the admin
# password.
#
# BACKUP has no password — it requires the sender's LXMF address to match
# an account (set in your profile) that's an admin or has the
# can_manage_backup permission (admin/permissions.mu). The full backup is
# sent back as plain text in the reply message (never written to disk).
#
# Every message must carry a valid LXMF signature from a known sender
# identity (see message_is_authentic()) — otherwise the sender address is
# forgeable and is dropped before any command is looked at.
#
# WIPE is a two-password, two-message, same-sender-bound emergency feature
# that irreversibly destroys the entire database, every file, AND this
# bot's own LXMF identity, then shuts the bot down. It requires both
# passwords to be set AND the feature explicitly enabled in
# admin/wipe_settings.mu — see that page and main.py's perform_full_wipe()
# for the full design rationale. This is meant for exactly one scenario:
# the node has been discovered in a repressive environment and the
# operator needs to destroy evidence and user-connection data right now,
# without web or shell access. Treat both passwords with the gravity that
# implies.
#
# Mirror mode (admin/mirror_settings.mu) lets one nomadNews site be a
# read-only copy of another. Two independent roles, either or both can be
# active on the same node:
#   - Origin role: replies to MIRROR_EXPORT/-/<password> with only public,
#     published content (see main.py's get_mirror_export_data()).
#   - Mirror role: a background thread periodically sends MIRROR_EXPORT to
#     a configured origin address; the reply (prefixed MIRROR_DATA/-/) is
#     recognized by sender address + prefix and applied directly — no
#     further reply is sent for it, to avoid a ping-pong loop between the
#     two bots.
#
# Category subscriptions work purely off the sender's LXMF address, no site
# account needed. Only public categories are subscribable (see
# main.py's subscribe_to_category() docstring). A background thread
# (digest_loop(), admin/subscriptions.mu) checks once every 10 minutes
# whether it's past the configured daily send hour and today's digest
# hasn't gone out yet; if so, every subscriber with at least one new
# article in their subscribed categories gets one combined message —
# overview first, then each new article's full text. No new articles that
# day means no message at all, for anyone.

import sys, os, time, json, threading, shutil
from queue import Queue

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as m  # noqa: E402  (path must be set up first)

import RNS
import LXMF

FIELD_SEP = "/-/"
ANNOUNCE_INTERVAL = 1800  # seconds

lxmf_dir = os.path.join(m.storage_path, "lxmf")
os.makedirs(lxmf_dir, exist_ok=True)
identity_path = os.path.join(lxmf_dir, "identity")

reply_queue = Queue()
message_router = None
local_delivery_destination = None
wipe_completed = False  # set True by handle_wipe_step2() on success; the
                        # main loop checks it after sending that reply, to
                        # destroy this bot's own identity and exit


def load_or_create_identity():
    if os.path.isfile(identity_path):
        identity = RNS.Identity.from_file(identity_path)
        RNS.log("nomadNews: loaded existing LXMF identity", RNS.LOG_INFO)
    else:
        identity = RNS.Identity()
        identity.to_file(identity_path)
        RNS.log("nomadNews: created new LXMF identity", RNS.LOG_INFO)
    return identity


def make_teaser(body, max_len=150):
    """Auto-derive a short teaser since the LXMF schema has no teaser field."""
    body = body.strip()
    if len(body) <= max_len:
        return body
    cut = body[:max_len].rsplit(" ", 1)[0]
    return cut + "…"


def handle_verify(code, sender_hex):
    """VERIFY/-/<code>: links the sending address to the account whose
    profile shows that code. Only reachable with a validated signature
    (lxmf_delivery), so sender_hex really is the address being linked."""
    if not m.lxmf_verify_rate_ok(sender_hex):
        return "Too many verification attempts. Please wait a while and try again."
    m.record_lxmf_verify_attempt(sender_hex)
    _ok, message = m.link_lxmf_address(sender_hex, code)
    return message


def handle_backup_request(sender_hex):
    """Handles a "BACKUP" command message. Requires the sender's LXMF
    address to match an account that's an admin or has can_manage_backup —
    unlike article submission, there's no shared password here, since a
    full data export is far more sensitive than a single article."""
    matched_user = m.find_user_by_lxmf_address(sender_hex)
    if not matched_user:
        return (f"No nomadNews account has this LXMF address linked: {sender_hex}\n"
                 "Open your nomadNews profile page and send the VERIFY message "
                 "shown there from this LXMF client to link it, then ask an "
                 "admin to grant you backup access if you don't already have it.")
    if not (matched_user["is_admin"] or m.can_manage_backup(matched_user)):
        return "You don't have permission to request backups."
    if not m.lxmf_backup_rate_ok(matched_user["id"]):
        return "You're requesting backups too fast. Please wait a while and try again."

    # Built in memory and sent only as message text — deliberately NOT
    # written to files_path (the node's public download directory): the
    # requester gets their copy in the LXMF reply, a file on the server
    # would only be one more copy that can leak.
    backup_json = m.build_backup_json()
    m.record_lxmf_backup_action(matched_user["id"])
    return f"Backup {m._now()} UTC:\n\n{backup_json}"


MIRROR_EXPORT_PREFIX = "MIRROR_EXPORT" + FIELD_SEP
MIRROR_DATA_PREFIX = "MIRROR_DATA" + FIELD_SEP


def handle_mirror_export_request(pw_candidate, sender_hex):
    """Origin role: replies to MIRROR_EXPORT/-/<password> with only public,
    published content, as a MIRROR_DATA/-/<json> message. No password set
    or feature disabled -> silently no special reply (falls through to
    normal message handling), same "don't leak that this exists" posture
    as handle_wipe_step1()."""
    if not m.mirror_export_is_enabled():
        return None
    if not m.mirror_export_rate_ok(sender_hex):
        return "Too many mirror export requests right now. Please try again later."
    if not m.password_failure_ok(sender_hex, "mirror"):
        return "Too many wrong mirror export passwords. Please try again later."
    # Every attempt counts toward the per-sender request limit — before,
    # only successful ones did, so wrong guesses were unlimited.
    m.record_mirror_export_action(sender_hex)
    if not m.verify_mirror_export_password(pw_candidate):
        m.record_password_failure(sender_hex, "mirror")
        return "Incorrect mirror export password."
    data = m.get_mirror_export_data()
    return MIRROR_DATA_PREFIX + json.dumps(data)


def handle_mirror_sync_payload(payload_text):
    """Mirror role: applies an inbound MIRROR_DATA payload. Returns nothing
    to send back — the caller treats a return of None from this branch as
    "no reply", so the two bots don't ping-pong each other."""
    try:
        payload = json.loads(payload_text)
    except Exception as e:
        RNS.log(f"nomadNews: mirror sync payload was not valid JSON: {e}", RNS.LOG_ERROR)
        return
    ok, msg = m.apply_mirror_sync_data(payload)
    if ok:
        RNS.log(f"nomadNews: mirror sync applied — {msg}", RNS.LOG_INFO)
    else:
        RNS.log(f"nomadNews: mirror sync FAILED — {msg}", RNS.LOG_ERROR)


WIPE_PREFIX = "WIPE" + FIELD_SEP


def handle_wipe_step1(pw1_candidate, sender_hex):
    """Returns a reply string, or None if this shouldn't produce any
    special response at all (feature disabled, or this sender is
    currently locked out) — the caller falls through to normal message
    handling in that case, so nothing about the wipe feature's existence
    or lockout state leaks to a sender who hasn't already proven they
    know password 1."""
    if not m.wipe_is_enabled():
        return None
    if not m.wipe_attempt_rate_ok(sender_hex):
        return None
    if not m.verify_wipe_password1(pw1_candidate):
        m.record_wipe_attempt(sender_hex, 1, False)
        return "Incorrect. This attempt has been logged."
    m.record_wipe_attempt(sender_hex, 1, True)
    m.set_wipe_pending(sender_hex)
    backup_text = m.get_articles_text_backup()
    return (
        "Password 1 accepted. Below is a backup of every published, "
        "pending, and rejected article — save this message now, it will "
        "not be recoverable after the wipe.\n\n"
        f"{backup_text}\n\n"
        "To proceed with the FULL, IRREVERSIBLE wipe, reply from this "
        f"same address within 15 minutes with:\nWIPE{FIELD_SEP}"
        f"<password 2>{FIELD_SEP}<notice text>\n"
        "Anything else, or doing nothing, cancels the request."
    )


def handle_wipe_step2(pw2_candidate, notice_text, sender_hex):
    """Only ever called when a pending step-1 request from this exact
    sender already exists (checked by the caller) — see the module-level
    docstring and main.py's perform_full_wipe() for what this does."""
    if not m.wipe_attempt_rate_ok(sender_hex):
        return None
    if not m.verify_wipe_password2(pw2_candidate):
        m.record_wipe_attempt(sender_hex, 2, False)
        return "Incorrect. This attempt has been logged. The pending request is still active."
    m.record_wipe_attempt(sender_hex, 2, True)
    m.clear_wipe_pending()
    ok, msg = m.perform_full_wipe(notice_text)
    if ok:
        global wipe_completed
        wipe_completed = True
        return ("Wipe complete. All data has been permanently destroyed. "
                "This bot is now shutting down and will not respond to "
                "further messages at this address.")
    return f"Wipe FAILED partway through: {msg} — data may be partially deleted, check the server directly."


SUBSCRIBE_PREFIX = "SUBSCRIBE" + FIELD_SEP
UNSUBSCRIBE_PREFIX = "UNSUBSCRIBE" + FIELD_SEP
LATEST_PREFIX = "LATEST" + FIELD_SEP
VERIFY_PREFIX = "VERIFY" + FIELD_SEP

# Fixed, hand-written text — deliberately NOT generated from the actual
# command list, so BACKUP/WIPE/MIRROR_EXPORT can never accidentally end up
# here. Those are privileged/dangerous commands; HELP is for what an
# ordinary sender is meant to discover on their own.
HELP_TEXT = (
    "nomadNews LXMF commands:\n\n"
    f"Submit an article for review:\n  Category{FIELD_SEP}Title{FIELD_SEP}Article text{FIELD_SEP}Sources\n\n"
    f"Publish directly (only if you have the publish password):\n"
    f"  Password{FIELD_SEP}Category{FIELD_SEP}Title{FIELD_SEP}Article text{FIELD_SEP}Sources\n\n"
    f"Get the latest articles in a category (default {m.LATEST_DEFAULT_COUNT}, max {m.LATEST_MAX_COUNT}):\n"
    f"  LATEST{FIELD_SEP}<category>\n  LATEST{FIELD_SEP}<category>{FIELD_SEP}<count>\n\n"
    f"Subscribe to a category (daily digest of new articles):\n  SUBSCRIBE{FIELD_SEP}<category>\n\n"
    f"Unsubscribe from one category:\n  UNSUBSCRIBE{FIELD_SEP}<category>\n\n"
    f"Unsubscribe from everything:\n  UNSUBSCRIBE\n\n"
    f"List your current subscriptions:\n  SUBSCRIPTIONS\n\n"
    f"Link this LXMF address to your nomadNews account (code from your profile page):\n"
    f"  VERIFY{FIELD_SEP}<code>\n\n"
    f"Show this help text:\n  HELP"
)


def handle_latest(cat_text, count_text, sender_hex):
    if not m.latest_rate_ok(sender_hex):
        return "You're requesting too fast. Please wait a bit and try again."
    category = m.find_category_by_text(cat_text)
    if not category:
        cats = ", ".join(c["name"] for c in m.get_categories() if c["visibility"] == "public")
        return f"Unknown category '{cat_text}'. Available: {cats}"
    if category["visibility"] != "public":
        return f"'{category['name']}' is a restricted category and isn't available via LXMF."
    count = m.safe_int(count_text, m.LATEST_DEFAULT_COUNT) if count_text else m.LATEST_DEFAULT_COUNT
    count = max(1, min(count, m.LATEST_MAX_COUNT))
    m.record_latest_action(sender_hex)
    m.promote_due_scheduled_articles()
    articles = m.get_articles(category_id=category["id"], status="published", limit=count)
    if not articles:
        return f"No published articles in '{category['name']}' yet."
    return m.format_latest_text(category, articles)


def handle_subscribe(cat_text, sender_hex):
    if not m.subscribe_rate_ok(sender_hex):
        return "You're subscribing/unsubscribing too fast. Please wait a bit and try again."
    category = m.find_category_by_text(cat_text)
    if not category:
        cats = ", ".join(c["name"] for c in m.get_categories() if c["visibility"] == "public")
        return f"Unknown category '{cat_text}'. Available: {cats}"
    if category["visibility"] != "public":
        return f"'{category['name']}' is a restricted category and can't be subscribed to via LXMF."
    if m.subscriptions_at_capacity():
        return "Subscriptions are temporarily closed — the site has reached its configured limit."
    m.subscribe_to_category(sender_hex, category["id"])
    m.record_subscribe_action(sender_hex)
    return f"Subscribed to '{category['name']}'. You'll get a daily digest whenever there's something new."


def handle_unsubscribe(cat_text, sender_hex):
    if not m.subscribe_rate_ok(sender_hex):
        return "You're subscribing/unsubscribing too fast. Please wait a bit and try again."
    if not cat_text:
        count = m.unsubscribe_all(sender_hex)
        m.record_subscribe_action(sender_hex)
        if count:
            return f"Unsubscribed from all {count} categor{'y' if count == 1 else 'ies'}."
        return "You had no subscriptions."
    category = m.find_category_by_text(cat_text)
    if not category:
        return f"Unknown category '{cat_text}'."
    removed = m.unsubscribe_from_category(sender_hex, category["id"])
    m.record_subscribe_action(sender_hex)
    if removed:
        return f"Unsubscribed from '{category['name']}'."
    return f"You weren't subscribed to '{category['name']}'."


def handle_subscriptions_list(sender_hex):
    cats = m.get_subscriptions_for(sender_hex)
    if not cats:
        return "You have no active subscriptions."
    return "Your subscriptions: " + ", ".join(c["name"] for c in cats)


def process_message(content, sender_hash):
    """Parses and applies one incoming message. Returns the reply text, or
    None if no reply should be sent at all (used only for inbound mirror
    sync payloads, to avoid a ping-pong loop between two bots).
    sender_hash: raw bytes, as delivered on the LXMessage."""
    sender_hex = RNS.hexrep(sender_hash, delimit=False)
    content = (content or "").strip()

    # Inbound mirror sync data: only ever recognized when this site is
    # actively mirroring AND the sender is the exact configured origin
    # address — anyone else sending this prefix just falls through to
    # normal handling below (mirror-role check is a precondition, not a
    # generic command everyone can trigger a reaction from).
    if (m.mirror_is_enabled()
            and sender_hex == m.get_setting(m.MIRROR_ORIGIN_ADDRESS_KEY, "")
            and content.startswith(MIRROR_DATA_PREFIX)):
        handle_mirror_sync_payload(content[len(MIRROR_DATA_PREFIX):])
        return None

    if content.startswith(WIPE_PREFIX):
        rest = content[len(WIPE_PREFIX):]
        pending_sender, _ = m.get_wipe_pending()
        step2_parts = rest.split(FIELD_SEP, maxsplit=1) if pending_sender == sender_hex else None
        if step2_parts and len(step2_parts) == 2:
            reply = handle_wipe_step2(step2_parts[0].strip(), step2_parts[1], sender_hex)
        else:
            reply = handle_wipe_step1(rest.strip(), sender_hex)
        if reply is not None:
            return reply
        # WIPE prefix present but the feature is disabled or this sender is
        # locked out — fall through silently, no special response at all.

    if content.startswith(MIRROR_EXPORT_PREFIX):
        pw_candidate = content[len(MIRROR_EXPORT_PREFIX):].strip()
        reply = handle_mirror_export_request(pw_candidate, sender_hex)
        if reply is not None:
            return reply
        # Export role disabled — fall through silently, same reasoning as WIPE.

    if content.upper() == "BACKUP":
        return handle_backup_request(sender_hex)

    if content.upper().startswith(VERIFY_PREFIX):
        return handle_verify(content[len(VERIFY_PREFIX):].strip(), sender_hex)

    # Subscriptions/help work regardless of mirror mode — they never create
    # local content that a mirror sync would silently overwrite.
    if content.startswith(SUBSCRIBE_PREFIX):
        return handle_subscribe(content[len(SUBSCRIBE_PREFIX):].strip(), sender_hex)

    if content.upper() == "UNSUBSCRIBE":
        return handle_unsubscribe("", sender_hex)
    if content.startswith(UNSUBSCRIBE_PREFIX):
        return handle_unsubscribe(content[len(UNSUBSCRIBE_PREFIX):].strip(), sender_hex)

    if content.upper() == "SUBSCRIPTIONS":
        return handle_subscriptions_list(sender_hex)

    if content.startswith(LATEST_PREFIX):
        latest_parts = content[len(LATEST_PREFIX):].split(FIELD_SEP, maxsplit=1)
        latest_cat = latest_parts[0].strip()
        latest_count = latest_parts[1].strip() if len(latest_parts) == 2 else ""
        return handle_latest(latest_cat, latest_count, sender_hex)

    if content.upper() == "HELP":
        return HELP_TEXT

    if m.mirror_is_enabled():
        origin = m.get_setting(m.MIRROR_ORIGIN_ADDRESS_KEY, "")
        return (f"This is a read-only mirror of {origin}. Submissions are "
                "disabled here — anything sent here would be silently "
                "discarded at the next sync anyway.")

    parts = content.split(FIELD_SEP, maxsplit=4)

    if len(parts) == 5:
        pw, cat_text, title, body, sources = [p.strip() for p in parts]
        publish_attempt = True
    elif len(parts) == 4:
        cat_text, title, body, sources = [p.strip() for p in parts]
        pw = None
        publish_attempt = False
    else:
        return (
            "Could not parse your message. Expected format:\n"
            f"Submit for review:  Category{FIELD_SEP}Title{FIELD_SEP}Article text{FIELD_SEP}Sources\n"
            f"Publish directly:   Password{FIELD_SEP}Category{FIELD_SEP}Title{FIELD_SEP}Article text{FIELD_SEP}Sources"
        )

    matched_user = m.find_user_by_lxmf_address(sender_hex)
    matched_user_id = matched_user["id"] if matched_user else None

    if not title or not body:
        m.log_lxmf_submission(sender_hex, matched_user_id, cat_text, title,
                               "rejected", "missing title/body")
        return "Title and article text are both required."

    category = m.find_category_by_text(cat_text)
    if not category:
        cats = ", ".join(c["name"] for c in m.get_categories())
        m.log_lxmf_submission(sender_hex, matched_user_id, cat_text, title,
                               "rejected", "unknown category")
        return f"Unknown category '{cat_text}'. Available: {cats}"

    if publish_attempt:
        if not m.lxmf_publish_password_is_set():
            m.log_lxmf_submission(sender_hex, matched_user_id, cat_text, title,
                                   "rejected", "no publish password configured")
            return "Direct publishing isn't set up yet (no password configured)."
        if not m.password_failure_ok(sender_hex, "publish"):
            m.log_lxmf_submission(sender_hex, matched_user_id, cat_text, title,
                                   "rejected", "too many wrong publish passwords")
            return ("Too many wrong publish password attempts. Please try again later. "
                    "Nothing was submitted.")
        if not m.verify_lxmf_publish_password(pw):
            m.record_password_failure(sender_hex, "publish")
            m.log_lxmf_submission(sender_hex, matched_user_id, cat_text, title,
                                   "rejected", "wrong publish password")
            return "Wrong publish password. Nothing was submitted."

    if matched_user:
        # Matched senders use their own account's normal per-account quota
        # (article_rate_ok) — same limit the web submission form uses.
        submitted_by = matched_user_id
        author_mode, author_name = "self", ""
        if not m.article_rate_ok(submitted_by):
            m.log_lxmf_submission(sender_hex, matched_user_id, cat_text, title,
                                   "rejected", "rate limited")
            return "You're submitting too fast. Please wait a few minutes and try again."
    else:
        # Unmatched senders share one fallback account, so article_rate_ok()
        # must NOT be used here — it would let one spammer exhaust every
        # other anonymous sender's quota too. Per-sender-hash limit plus a
        # sitewide backstop instead (same two-tier pattern used for
        # anonymous submissions elsewhere in the suite).
        submitted_by = m.get_or_create_lxmf_fallback_user()
        author_mode, author_name = "other", f"LXMF ({sender_hex[:8]})"
        if not m.lxmf_sender_rate_ok(sender_hex):
            m.log_lxmf_submission(sender_hex, matched_user_id, cat_text, title,
                                   "rejected", "rate limited (sender)")
            return "You're submitting too fast. Please wait a few minutes and try again."
        if not m.lxmf_global_rate_ok():
            m.log_lxmf_submission(sender_hex, matched_user_id, cat_text, title,
                                   "rejected", "rate limited (global)")
            return "Too many submissions right now. Please try again in a few minutes."

    teaser = make_teaser(body)
    article_id = m.create_article(
        category["id"], title, teaser, body, sources,
        author_mode, author_name, submitted_by, None, [],
        auto_publish=publish_attempt
    )
    if matched_user:
        m.record_article_action(submitted_by)
    else:
        m.record_lxmf_sender_action(sender_hex)
        m.record_lxmf_global_action()

    outcome = "published" if publish_attempt else "pending"
    m.log_lxmf_submission(sender_hex, matched_user_id, cat_text, title,
                           outcome, "", article_id)

    if publish_attempt:
        return f'Published! "{title}" is now live.'
    return f'Submitted! "{title}" is waiting for editor review.'


def message_is_authentic(message):
    """True only if LXMF could verify the message's signature against the
    claimed sender's known identity. LXMRouter hands EVERY message to the
    delivery callback, including ones whose signature is invalid
    (SIGNATURE_INVALID) or couldn't be checked because the sender's
    identity isn't known yet (SOURCE_UNKNOWN) — in both cases source_hash
    is just an unauthenticated claim anyone can put in a message. Every
    sender-bound decision in this bot (mirror origin check, WIPE sender
    binding, BACKUP permission lookup, account attribution, subscriptions)
    depends on source_hash being real, so unverified messages are dropped
    outright instead of being processed with a spoofable sender."""
    return getattr(message, "signature_validated", False) is True


def lxmf_delivery(message):
    sender_hash = message.source_hash
    if not message_is_authentic(message):
        reason = getattr(message, "unverified_reason", None)
        if reason == LXMF.LXMessage.SOURCE_UNKNOWN:
            # Legitimate first contact from a sender whose announce we
            # haven't seen yet: ask the network for their path/identity so
            # a resend after it arrives can be verified. No reply is
            # possible anyway — replying needs that same identity.
            RNS.log("nomadNews: dropped message with unverifiable signature "
                    "(sender identity unknown) — requesting path, sender can retry",
                    RNS.LOG_NOTICE)
            try:
                RNS.Transport.request_path(sender_hash)
            except Exception:
                pass
        else:
            RNS.log("nomadNews: dropped message with INVALID signature (spoofed sender?)",
                    RNS.LOG_WARNING)
        return
    try:
        content = message.content_as_string() or ""
    except Exception:
        content = ""
    # No sender address in the log: logs (tmux scrollback, the Reticulum
    # logfile) live outside the database and survive the emergency WIPE, so
    # logging every sender would keep a list of who contacted this node.
    RNS.log("nomadNews: message received", RNS.LOG_DEBUG)
    try:
        reply_text = process_message(content, sender_hash)
    except Exception as e:
        RNS.log(f"nomadNews: error processing message: {e}", RNS.LOG_ERROR)
        reply_text = "Sorry, something went wrong processing your submission."
    if reply_text is not None:
        reply_queue.put((sender_hash, reply_text))


def send_reply(sender_hash, text):
    destination_identity = RNS.Identity.recall(sender_hash)
    if destination_identity is None:
        RNS.log("nomadNews: no known path for sender, requesting one (reply will not be resent automatically)",
                RNS.LOG_WARNING)
        RNS.Transport.request_path(sender_hash)
        return
    dest = RNS.Destination(destination_identity, RNS.Destination.OUT,
                            RNS.Destination.SINGLE, "lxmf", "delivery")
    lxm = LXMF.LXMessage(dest, local_delivery_destination, text, title="nomadNews",
                          desired_method=LXMF.LXMessage.DIRECT)
    lxm.try_propagation_on_fail = True
    message_router.handle_outbound(lxm)


def send_to_address(dest_hex, text):
    """Like send_reply(), but for a proactive outbound message (not a reply
    to something just received) — used by mirror_sync_loop() to send the
    MIRROR_EXPORT request to a configured origin address."""
    try:
        dest_hash = bytes.fromhex(dest_hex)
    except ValueError:
        RNS.log(f"nomadNews: mirror origin address is not valid hex: {dest_hex!r}", RNS.LOG_ERROR)
        return
    destination_identity = RNS.Identity.recall(dest_hash)
    if destination_identity is None:
        RNS.log("nomadNews: no known path to mirror origin yet, requesting one "
                "(will retry on the next sync cycle)", RNS.LOG_WARNING)
        RNS.Transport.request_path(dest_hash)
        return
    dest = RNS.Destination(destination_identity, RNS.Destination.OUT,
                            RNS.Destination.SINGLE, "lxmf", "delivery")
    lxm = LXMF.LXMessage(dest, local_delivery_destination, text, title="nomadNews",
                          desired_method=LXMF.LXMessage.DIRECT)
    lxm.try_propagation_on_fail = True
    message_router.handle_outbound(lxm)


def announce_loop():
    while True:
        local_delivery_destination.announce()
        RNS.log("nomadNews: announced LXMF destination", RNS.LOG_INFO)
        time.sleep(ANNOUNCE_INTERVAL)


def mirror_sync_loop():
    """Mirror role: periodically requests fresh content from the configured
    origin. The reply is handled entirely by process_message()'s MIRROR_DATA
    branch above — this loop only ever sends, never waits for or matches a
    response, since LXMF is store-and-forward and delivery can be delayed
    well past this loop's own sleep interval."""
    while True:
        if m.mirror_is_enabled():
            origin = m.get_setting(m.MIRROR_ORIGIN_ADDRESS_KEY, "")
            pw = m.get_setting(m.MIRROR_ORIGIN_PW_KEY, "")
            try:
                send_to_address(origin, MIRROR_EXPORT_PREFIX + pw)
                m.set_setting(m.MIRROR_LAST_ATTEMPT_AT_KEY, m._now())
                RNS.log(f"nomadNews: sent mirror sync request to {origin}", RNS.LOG_INFO)
            except Exception as e:
                RNS.log(f"nomadNews: mirror sync request failed: {e}", RNS.LOG_ERROR)
            time.sleep(m.mirror_sync_interval_seconds())
        else:
            time.sleep(60)


DIGEST_POLL_INTERVAL = 600  # seconds between due-checks


def _send_digest_to_all_subscribers():
    since = m.get_digest_last_run_at()
    sent = 0
    for sender_hex in m.get_all_subscriber_hashes():
        try:
            text = m.build_digest_text(sender_hex, since)
            if text:
                send_to_address(sender_hex, text)
                sent += 1
        except Exception as e:
            RNS.log(f"nomadNews: failed to send a digest: {e}", RNS.LOG_ERROR)
    m.set_digest_last_run_at(m._now())
    m.set_digest_last_sent_date(m._today())
    RNS.log(f"nomadNews: daily digest sent to {sent} subscriber(s)", RNS.LOG_INFO)


def run_digest_if_due():
    """One check-and-maybe-send tick, called by digest_loop() every
    DIGEST_POLL_INTERVAL seconds. Kept as its own function (not inlined
    into the loop) so it's directly testable without a real sleep loop."""
    # This process imports main.py once and then runs for days, so its
    # import-time cleanup() never fires again — promote due scheduled
    # articles here, before any digest is built from status='published'.
    m.promote_due_scheduled_articles()

    if m.digest_force_send_requested():
        m.set_digest_force_send(False)
        _send_digest_to_all_subscribers()
        return

    if not m.get_digest_last_run_at():
        # First tick ever: establish the baseline without sending, so the
        # first run doesn't dump the entire article history on every
        # subscriber at once.
        m.set_digest_last_run_at(m._now())
        return

    if m.get_digest_last_sent_date() == m._today():
        return  # already sent today

    if m._dt_now().hour < m.get_digest_send_hour():
        return  # not yet time — same UTC clock the rest of the app uses

    _send_digest_to_all_subscribers()


def digest_loop():
    while True:
        try:
            run_digest_if_due()
        except Exception as e:
            RNS.log(f"nomadNews: digest loop error: {e}", RNS.LOG_ERROR)
        time.sleep(DIGEST_POLL_INTERVAL)


def destroy_own_identity_and_exit():
    """Called once, right after the final wipe-confirmation reply has been
    handed to the router — destroys this bot's own LXMF identity (per
    explicit request: full break, no link to the pre-wipe address survives)
    and exits. Must be run manually afterwards; on next start
    load_or_create_identity() will generate a brand new, unannounced one."""
    RNS.log("nomadNews: wipe complete — destroying local LXMF identity and exiting", RNS.LOG_INFO)
    try:
        if os.path.isfile(identity_path):
            m.secure_delete_file(identity_path)
    except Exception:
        pass
    try:
        shutil.rmtree(lxmf_dir, ignore_errors=True)
    except Exception:
        pass
    os._exit(0)


def main():
    global message_router, local_delivery_destination

    RNS.Reticulum()
    identity = load_or_create_identity()
    message_router = LXMF.LXMRouter(identity=identity, storagepath=lxmf_dir)
    local_delivery_destination = message_router.register_delivery_identity(
        identity, display_name=f"{m.site_name} Submissions"
    )
    message_router.register_delivery_callback(lxmf_delivery)

    address_hex = RNS.hexrep(local_delivery_destination.hash, delimit=False)
    m.set_setting("lxmf_bot_address", address_hex)

    print("nomadNews LXMF bot ready.")
    print(f"Submission address: {address_hex}")
    print(f"Submit for review:  Category{FIELD_SEP}Title{FIELD_SEP}Article text{FIELD_SEP}Sources")
    print(f"Publish directly:   Password{FIELD_SEP}Category{FIELD_SEP}Title{FIELD_SEP}Article text{FIELD_SEP}Sources")
    print("Request a backup:   BACKUP  (requires admin or can_manage_backup permission)")
    if m.wipe_is_enabled():
        print("Emergency wipe:     ENABLED — see admin/wipe_settings.mu")
    if m.mirror_export_is_enabled():
        print("Mirror export:      ENABLED — other sites can mirror this one")
    if m.mirror_is_enabled():
        print(f"Mirror mode:        ENABLED — mirroring {m.get_setting(m.MIRROR_ORIGIN_ADDRESS_KEY, '')}")
    print(f"Subscriptions:      SUBSCRIBE{FIELD_SEP}<category>  ·  daily digest at "
          f"{m.get_digest_send_hour():02d}:00 UTC  ·  HELP for the full command list")
    print("Press Ctrl+C to stop.")

    threading.Thread(target=announce_loop, daemon=True).start()
    threading.Thread(target=mirror_sync_loop, daemon=True).start()
    threading.Thread(target=digest_loop, daemon=True).start()

    try:
        while True:
            while not reply_queue.empty():
                sender_hash, text = reply_queue.get()
                try:
                    send_reply(sender_hash, text)
                except Exception as e:
                    RNS.log(f"nomadNews: failed to send reply: {e}", RNS.LOG_ERROR)
                if wipe_completed:
                    # brief pause so the outbound send actually leaves before
                    # the identity it was sent from gets torn down
                    time.sleep(3)
                    destroy_own_identity_and_exit()
            time.sleep(2)
    except KeyboardInterrupt:
        print("\nStopping.")


if __name__ == "__main__":
    main()
