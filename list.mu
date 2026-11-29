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
print(f">>{m.mu(lst['name'])}")
print()

articles = m.get_list_items(lid)
if not articles:
    print("`F777This list is empty.`f")
for art in articles:
    cat = m.get_category(art["category_id"])
    remove_link = f"`[Remove`{m.page_path}/list.mu`id={lid}|action=remove|aid={art['id']}|session={token}]"
    # A saved article can later be withdrawn/rejected, or the user can lose
    # access to its restricted category — then its title must not be shown
    # anymore; keep a placeholder so the entry can still be removed.
    if art["status"] != "published" or not cat or not m.can_see_category(user, cat):
        print(f"`F777(article no longer available)`f  {remove_link}")
        continue
    print(f"{m.category_badge(cat)}  `[{m.mu_label(art['title'])}`{m.page_path}/article.mu`id={art['id']}|session={token}]`f  "
          f"{remove_link}")

m.print_footer()
