#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.require_login(token)

m.print_header()
print(m.nav_bar(user, token))

lid_s = os.environ.get("var_id", "")
lid   = int(lid_s) if lid_s.isdigit() else 0
lst   = m.get_list(lid) if lid else None

if not lst or lst["user_id"] != user["id"]:
    print()
    m.error("List not found.")
    m.print_footer()
    sys.exit()

action = os.environ.get("var_action", "")
if action == "remove":
    aid = m.safe_int(os.environ.get("var_aid", "0"))
    m.remove_from_list(lid, aid)
    m.success("Removed from list.")

print()
print(f">>{lst['name']}")
print()

articles = m.get_list_items(lid)
if not articles:
    print("`F777This list is empty.`f")
for art in articles:
    cat = m.get_category(art["category_id"])
    print(f"{m.category_badge(cat)}  `[{art['title']}`{m.page_path}/article.mu`id={art['id']}|session={token}]`f  "
          f"`[Remove`{m.page_path}/list.mu`id={lid}|action=remove|aid={art['id']}|session={token}]")

m.print_footer()
