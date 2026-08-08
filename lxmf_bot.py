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
#
# The publish password is set in the admin panel
# (:/page/news/admin/lxmf_submissions.mu). Anyone who knows it can publish
# straight to any category with no editor review — treat it like the admin
# password.
#
# BACKUP has no password — it requires the sender's LXMF address to match
# an account (set in your profile) that's an admin or has the
# can_manage_backup permission (admin/permissions.mu). The full backup is
# sent back as plain text in the reply message.

import sys, os, time, threading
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


def handle_backup_request(sender_hex):
    """Handles a "BACKUP" command message. Requires the sender's LXMF
    address to match an account that's an admin or has can_manage_backup —
    unlike article submission, there's no shared password here, since a
    full data export is far more sensitive than a single article."""
    matched_user = m.find_user_by_lxmf_address(sender_hex)
    if not matched_user:
        return (f"No nomadNews account has this LXMF address linked: {sender_hex}\n"
                 "Note this is your LXMF *destination* address, not your node "
                 "identity hash used for login — they're different values "
                 "even though they come from the same identity. Copy the "
                 "address above into the \"LXMF address\" field on your "
                 "nomadNews profile page, then ask an admin to grant you "
                 "backup access if you don't already have it.")
    if not (matched_user["is_admin"] or m.can_manage_backup(matched_user)):
        return "You don't have permission to request backups."
    if not m.lxmf_backup_rate_ok(matched_user["id"]):
        return "You're requesting backups too fast. Please wait a while and try again."

    filename = m.export_backup()
    path = os.path.join(m.files_path, filename)
    with open(path, "r", encoding="utf-8") as f:
        backup_json = f.read()
    m.record_lxmf_backup_action(matched_user["id"])
    return f"Backup {filename}:\n\n{backup_json}"


def process_message(content, sender_hash):
    """Parses and applies one incoming message. Returns the reply text.
    sender_hash: raw bytes, as delivered on the LXMessage."""
    sender_hex = RNS.hexrep(sender_hash, delimit=False)
    content = (content or "").strip()

    if content.upper() == "BACKUP":
        return handle_backup_request(sender_hex)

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
        if not m.verify_lxmf_publish_password(pw):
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


def lxmf_delivery(message):
    try:
        content = message.content_as_string() or ""
    except Exception:
        content = ""
    sender_hash = message.source_hash
    RNS.log(f"nomadNews: message from {RNS.hexrep(sender_hash, delimit=False)}", RNS.LOG_INFO)
    try:
        reply_text = process_message(content, sender_hash)
    except Exception as e:
        RNS.log(f"nomadNews: error processing message: {e}", RNS.LOG_ERROR)
        reply_text = "Sorry, something went wrong processing your submission."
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


def announce_loop():
    while True:
        local_delivery_destination.announce()
        RNS.log("nomadNews: announced LXMF destination", RNS.LOG_INFO)
        time.sleep(ANNOUNCE_INTERVAL)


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
    print("Press Ctrl+C to stop.")

    threading.Thread(target=announce_loop, daemon=True).start()

    try:
        while True:
            while not reply_queue.empty():
                sender_hash, text = reply_queue.get()
                try:
                    send_reply(sender_hash, text)
                except Exception as e:
                    RNS.log(f"nomadNews: failed to send reply: {e}", RNS.LOG_ERROR)
            time.sleep(2)
    except KeyboardInterrupt:
        print("\nStopping.")


if __name__ == "__main__":
    main()
