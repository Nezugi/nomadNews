#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.require_admin(token)

back = f"{m.page_path}/admin/admin.mu`session={token}"
print(f">{m.mu(m.site_name)} — Rejected Submissions")
print(m.nav_bar(user, token, back_url=back))

action = os.environ.get("var_action", "")
if action == "restore":
    aid = m.safe_int(os.environ.get("var_id", "0"))
    m.restore_rejected_article(aid)
    m.success("Restored to the review queue.")

print()

articles = m.get_rejected_articles()
if not articles:
    print("`F777Nothing here.`f")
for art in articles:
    cat = m.get_category(art["category_id"])
    submitter = m.get_user_by_id(art["submitted_by"])
    print(f"{m.category_badge(cat)}  `!{m.mu(art['title'])}`!  by {m.mu(submitter['username']) if submitter else '?'}")
    print(f"`F777Rejected: {m.mu(art['rejection_reason']) or '(no reason given)'}`f")
    print(f"`[View`{m.page_path}/article.mu`id={art['id']}|preview=1|session={token}]  "
          f"`[Restore to Review Queue`{m.page_path}/admin/rejected_archive.mu`action=restore|id={art['id']}|session={token}]")
    print()

m.print_footer()
