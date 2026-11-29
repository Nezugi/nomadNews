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
print(f">{m.mu(m.site_name)} — Emergency Wipe")
print(m.nav_bar(user, token, back_url=back))

if action == "save_passwords":
    pw1 = os.environ.get("field_wipe_pw1", "")
    pw2 = os.environ.get("field_wipe_pw2", "")
    if not pw1 or not pw2:
        m.error("Both passwords are required.")
    elif len(pw1) < 8 or len(pw2) < 8:
        m.error("Both passwords must be at least 8 characters.")
    elif pw1 == pw2:
        m.error("The two passwords must be different from each other.")
    else:
        m.set_wipe_passwords(pw1, pw2)
        m.success("Both wipe passwords updated. The feature is still disabled — enable it below when ready.")

if action == "toggle_enabled":
    if not m.wipe_is_enabled() and not m.wipe_passwords_are_set():
        m.error("Set both passwords before enabling this feature.")
    else:
        m.set_wipe_enabled(not m.wipe_is_enabled())
        m.success("Emergency wipe enabled." if m.wipe_is_enabled() else "Emergency wipe disabled.")

print()
print("`Ff55⚠ IRREVERSIBLE. Reads this whole page before touching it.`f")
print()
print("`F777Sends everything below through this bot's LXMF address to")
print("permanently destroy this entire site — every user, article, comment,")
print("session, backup file, and this bot's own LXMF identity. Intended")
print("for exactly one situation: this node has been discovered in a")
print("repressive environment and you need to destroy evidence and")
print("user-connection data right now, with no web or shell access left.`f")
print()
print("`F777Message 1 (from anywhere):`f")
print("`F4afWIPE/-/<password 1>`f")
print("`F777Correct password 1 replies with a text backup of all published/")
print("pending/rejected articles, then arms a 15-minute window.`f")
print()
print("`F777Message 2 (must be from the SAME LXMF address as message 1,")
print("within 15 minutes):`f")
print("`F4afWIPE/-/<password 2>/-/<notice text>`f")
print("`F777Correct password 2 wipes everything. The notice text becomes the")
print("only article left afterward, shown as Breaking News. The bot then")
print("deletes its own identity and shuts down — starting it again gets a")
print("brand new, unannounced LXMF address. To use the site again, create a")
print("new admin account (`!python3 create_admin.py`!).`f")

print()
print(">>Status")
if m.wipe_is_enabled():
    print("`Ff55ENABLED`f — both passwords are set and this feature is live.")
    print(f"`[Disable`{m.page_path}/admin/wipe_settings.mu`action=toggle_enabled|session={token}]")
elif m.wipe_passwords_are_set():
    print("`F777Passwords are set, but the feature is disabled.`f")
    print(f"`[Enable`{m.page_path}/admin/wipe_settings.mu`action=toggle_enabled|session={token}]")
else:
    print("`F777Not configured — set both passwords below first.`f")

print()
print(">>Set / Change Passwords")
print("`F777This never shows the current passwords, only whether they're set.`f")
print("Password 1 (backup + arm):")
print("`B333`<!24|wipe_pw1`>`b")
print("Password 2 (confirm + wipe):")
print("`B333`<!24|wipe_pw2`>`b")
print(f"`[Save Both`{m.page_path}/admin/wipe_settings.mu`*|action=save_passwords|session={token}]")

print()
print(">>Early Warning — Recent WIPE Attempts")
print("`F777Anyone probing this feature shows up here, successful or not —")
print("repeated failures from one address can itself be a sign that")
print("something is wrong.`f")
attempts = m.get_wipe_attempts(limit=30)
if not attempts:
    print("`F777No attempts recorded.`f")
else:
    seen_senders = set()
    for a in attempts:
        col = "F1a6" if a["success"] else "Ff55"
        outcome = "OK" if a["success"] else "FAILED"
        sender_short = a["sender_hash"][:10] if a["sender_hash"] else "?"
        locked = ""
        if a["sender_hash"] not in seen_senders:
            seen_senders.add(a["sender_hash"])
            if not m.wipe_attempt_rate_ok(a["sender_hash"]):
                locked = "  `Ff55[currently locked out]`f"
        print(f"`{col}[STEP {a['step']} {outcome}]`f  `F777{m.fmt_time(a['created_at'])}`f  "
              f"`F555{sender_short}...`f{locked}")

m.print_footer()
