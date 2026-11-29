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
print(f">{m.mu(m.site_name)} — Category Subscriptions")
print(m.nav_bar(user, token, back_url=back))

if action == "save_hour":
    hour = m.safe_int(os.environ.get("field_digest_hour", ""), -1)
    if hour < 0 or hour > 23:
        m.error("Hour must be between 0 and 23.")
    else:
        m.set_digest_send_hour(hour)
        m.success(f"Digest send hour set to {hour:02d}:00 UTC.")

if action == "force_send":
    m.set_digest_force_send(True)
    m.success("Requested — the next check (within 10 minutes, requires lxmf_bot.py to be running) "
              "will send digests immediately, ignoring the date/hour schedule.")

print()
print("`F777Anyone can subscribe to a public category over LXMF (SUBSCRIBE/-/<category>,")
print("see HELP) without needing an account here. Once a day, each subscriber with at")
print("least one new article in their subscribed categories gets one combined message —")
print("an overview, then each new article's full text. Nobody gets a message on a day")
print("with nothing new.`f")

print()
print(">>Schedule")
print(f"`F777Times are UTC, the same clock the rest of the site uses internally —")
print("not necessarily your local time.`f")
print("Send hour (0-23):")
print(f"`B333`<3|digest_hour`{m.get_digest_send_hour()}>`b")
print(f"`[Save`{m.page_path}/admin/subscriptions.mu`*|action=save_hour|session={token}]")

print()
print(">>Status")
last_run  = m.get_digest_last_run_at()
last_sent = m.get_digest_last_sent_date()
print(f"`F777Last digest run:   `f{m.fmt_time(last_run) if last_run else 'never yet'}")
print(f"`F777Last sent on date: `f{last_sent or 'never yet'}")
total = m._table_count("category_subscriptions")
cap = m.get_limit("max_total_subscriptions")
print(f"`F777Total subscriptions: `f{total} / {cap}")
print()
print("`F777Forces the next check to send immediately, ignoring the date/hour schedule —")
print("useful for testing. Still sends nothing to subscribers with no new articles.`f")
print(f"`[Force Send Now`{m.page_path}/admin/subscriptions.mu`action=force_send|session={token}]")

print()
print(">>Subscribers per Category")
counts = m.get_subscription_counts()
cats = [c for c in m.get_categories() if c["visibility"] == "public"]
if not cats:
    print("`F777No public categories exist yet.`f")
else:
    for c in cats:
        n = counts.get(c["id"], 0)
        print(f"{m.category_badge(c)}  `F777{n} subscriber{'s' if n != 1 else ''}`f")
restricted = [c for c in m.get_categories() if c["visibility"] != "public"]
if restricted:
    print()
    print("`F777Restricted categories aren't subscribable via LXMF and are omitted above.`f")

m.print_footer()
