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
print(f">{m.mu(m.site_name)} — Breaking News")
print(m.nav_bar(user, token, back_url=back))

if action == "unset":
    aid = m.safe_int(os.environ.get("var_id", "0"))
    m.unset_breaking_news(aid)
    m.success("Removed from Breaking News.")

print()
print(f"`F777Max. {m.MAX_BREAKING_NEWS} active at once, auto-expires after {m.BREAKING_NEWS_TTL_HOURS}h.`f")
print()

active = m.get_active_breaking_news()
if not active:
    print("`F777None active.`f")
for art in active:
    cat = m.get_category(art["category_id"])
    print(f"{m.category_badge(cat)}  `!{m.mu(art['title'])}`!  `F777(since {m.fmt_time(art['breaking_set_at'])})`f")
    if art["breaking_headline"]:
        print(f"`F777{m.mu(art['breaking_headline'])}`f")
    print(f"`[Remove`{m.page_path}/admin/breaking_news.mu`action=unset|id={art['id']}|session={token}]")
    print()

m.print_footer()
