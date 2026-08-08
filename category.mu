#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.get_session_user(token)

cid_s = os.environ.get("var_id", "")
cid   = int(cid_s) if cid_s.isdigit() else 0
cat   = m.get_category(cid) if cid else None

m.print_header()
print(m.nav_bar(user, token))

if not cat:
    print()
    m.error("Category not found.")
    m.print_footer()
    sys.exit()

if not m.can_see_category(user, cat):
    print()
    m.error("You don't have access to this category.")
    m.print_footer()
    sys.exit()

print()
print(m.category_badge(cat))
if cat["description"]:
    print(f"`F777{cat['description']}`f")
print()

articles = m.get_articles(category_id=cid, status="published", limit=100)
pinned_ids = {a["id"] for a in m.get_pinned_articles()}
if not articles:
    print("`F777No articles in this category yet.`f")
for art in articles:
    pin_tag = " `F4af📌`f" if art["id"] in pinned_ids else ""
    breaking_tag = " " + m.breaking_badge("[BREAKING]") if art["is_breaking"] else ""
    print(f"`[{art['title']}`{m.page_path}/article.mu`id={art['id']}|session={token}]`f{pin_tag}{breaking_tag}{m.new_badge(art['published_at'])}")
    if art["teaser"]:
        print(f"`F777{art['teaser']}`f")
    print(f"`F777by {m.author_display(art)}  ·  {m.fmt_time(art['published_at'])}  ·  {art['views']} views`f")
    print()

m.print_footer()
