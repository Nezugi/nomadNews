#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token  = os.environ.get("var_session", "")
user   = m.get_session_user(token)
action = os.environ.get("var_action", "")

action_ok, action_msg = None, ""
if action in ("web_subscribe", "web_unsubscribe") and user:
    cid_s = os.environ.get("var_cat_id", "")
    if cid_s.isdigit():
        action_ok, action_msg = m.web_subscribe_toggle(user, int(cid_s), action == "web_subscribe")

m.print_header("Categories")
print(m.nav_bar(user, token))
print()
if action_msg:
    (m.success if action_ok else m.error)(action_msg)
    print()

address = (user["lxmf_address"] or "").strip().lower() if user else ""

for cat in m.get_visible_categories(user):
    print(f"{m.category_badge(cat)}  `[view`{m.page_path}/category.mu`id={cat['id']}|session={token}]")
    if cat["description"]:
        print(f"`F777{cat['description']}`f")
    if user and cat["visibility"] == "public":
        if not address:
            print("`F777Set your LXMF address in your profile to subscribe.`f")
        elif m.is_subscribed(address, cat["id"]):
            print(f"`[Unsubscribe`{m.page_path}/categories.mu`action=web_unsubscribe|cat_id={cat['id']}|session={token}]")
        else:
            print(f"`[Subscribe`{m.page_path}/categories.mu`action=web_subscribe|cat_id={cat['id']}|session={token}]")
    print()

m.print_footer()
