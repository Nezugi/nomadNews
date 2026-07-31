#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.require_admin(token)

back = f"{m.page_path}/admin/admin.mu`session={token}"
print(f">{m.site_name} — Rejected Submissions")
print(m.nav_bar(user, token, back_url=back))
print()

articles = m.get_rejected_articles()
if not articles:
    print("`F777Nothing here.`f")
for art in articles:
    cat = m.get_category(art["category_id"])
    submitter = m.get_user_by_id(art["submitted_by"])
    print(f"{m.category_badge(cat)}  `!{art['title']}`!  by {submitter['username'] if submitter else '?'}")
    print(f"`F777Rejected: {art['rejection_reason'] or '(no reason given)'}`f")
    print()

m.print_footer()
