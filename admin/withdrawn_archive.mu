#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.require_admin(token)

back = f"{m.page_path}/admin/admin.mu`session={token}"
print(f">{m.mu(m.site_name)} — Withdrawn Articles")
print(m.nav_bar(user, token, back_url=back))

action = os.environ.get("var_action", "")
if action == "restore":
    aid = m.safe_int(os.environ.get("var_id", "0"))
    m.restore_withdrawn_article(aid)
    m.success("Restored — published again.")

print()

articles = m.get_withdrawn_articles()
if not articles:
    print("`F777Nothing here.`f")
for art in articles:
    cat = m.get_category(art["category_id"])
    withdrawer = m.get_user_by_id(art["withdrawn_by"]) if art["withdrawn_by"] else None
    print(f"{m.category_badge(cat)}  `!{m.mu(art['title'])}`!")
    print(f"`F777Withdrawn by {m.mu(withdrawer['username']) if withdrawer else '?'}: {m.mu(art['withdrawn_reason']) or '(no reason given)'}`f")
    print(f"`[View`{m.page_path}/article.mu`id={art['id']}|preview=1|session={token}]  "
          f"`[Restore (Publish Again)`{m.page_path}/admin/withdrawn_archive.mu`action=restore|id={art['id']}|session={token}]")
    print()

m.print_footer()
