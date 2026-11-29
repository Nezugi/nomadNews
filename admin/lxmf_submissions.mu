#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main as m

print("#!c=0")
token  = os.environ.get("var_session", "")
user   = m.require_admin(token)
action = os.environ.get("var_action", "")

back = f"{m.page_path}/admin/admin.mu`session={token}"
print(f">{m.mu(m.site_name)} — LXMF Submissions")
print(m.nav_bar(user, token, back_url=back))

if action == "save_password":
    pw = os.environ.get("field_publish_password", "")
    if not pw:
        m.error("Password cannot be empty.")
    elif len(pw) < 6:
        m.error("Password must be at least 6 characters.")
    else:
        m.set_lxmf_publish_password(pw)
        m.success("Publish password updated.")

print()
print(">>Submission Address")
bot_address = m.get_setting("lxmf_bot_address", "")
if bot_address:
    print(f"`F777Send articles to:`f {m.lxmf_link(bot_address)}")
else:
    print("`Ff55No address yet — the bot has never been started.`f")
    print("`F777Run `!python3 lxmf_bot.py`! in the nomadNews directory (e.g. in tmux/screen — it needs to keep running).`f")

print()
print(">>Message Format")
print("`F777Submit for review (goes into the editor queue):`f")
print("`F4afCategory/-/Title/-/Article text/-/Sources`f")
print("`F777Publish immediately, no review (needs the password below):`f")
print("`F4afPassword/-/Category/-/Title/-/Article text/-/Sources`f")
print("`Ff55Anyone with the password can publish straight to any category —`f")
print("`Ff55treat it like the admin password.`f")
print("`F777Request a full backup (sent back as text, no password — needs`f")
print("`F777the account's LXMF address linked in its profile, plus admin or`f")
print("`F777the \"Create & download backups\" permission from Editor Permissions):`f")
print("`F4afBACKUP`f")

print()
print(">>Direct-Publish Password")
if m.lxmf_publish_password_is_set():
    print("`F1a6A password is currently set.`f")
else:
    print("`Ff55No password set — direct publishing is disabled until you set one.`f")
print("New password (min. 6 characters):")
print("`B333`<!20|publish_password`>`b")
print(f"`[Save`{m.page_path}/admin/lxmf_submissions.mu`*|action=save_password|session={token}]")

print()
print(">>Recent Submissions")
rows = m.get_lxmf_submissions(limit=30)
if not rows:
    print("`F777No LXMF submissions yet.`f")
else:
    OUTCOME_COLOR = {"published": "F1a6", "pending": "F4af", "rejected": "Ff55"}
    for row in rows:
        col = OUTCOME_COLOR.get(row["outcome"], "F777")
        when = m.fmt_time(row["created_at"])
        sender_short = row["sender_hash"][:10] if row["sender_hash"] else "?"
        print("-")
        print(f"`{col}[{row['outcome'].upper()}]`f  `F777{when}`f  `F555{sender_short}...`f")
        title_s = row["title"] or "(no title)"
        # Title, category text and reason come from anonymous LXMF senders
        print(f"`F4af{m.mu(title_s)}`f  `F777{m.mu(row['category_text'])}`f")
        if row["matched_user_id"]:
            u = m.get_user_by_id(row["matched_user_id"])
            if u:
                print(f"`F777Matched account:`f {m.mu(u['username'])}")
        if row["reason"]:
            print(f"`F555{m.mu(row['reason'])}`f")
        if row["article_id"]:
            print(f"`[View article`{m.page_path}/article.mu`id={row['article_id']}|session={token}]")

m.print_footer()
