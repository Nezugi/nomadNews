#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.get_session_user(token)

tid_s = os.environ.get("var_id", "")
tid   = int(tid_s) if tid_s.isdigit() else 0

m.print_header()
print(m.nav_bar(user, token))

con = m.get_db()
tag_row = con.execute("SELECT * FROM tags WHERE id=?", (tid,)).fetchone()
con.close()

if not tag_row:
    print()
    m.error("Tag not found.")
    m.print_footer()
    sys.exit()

print()
print(f">>#{tag_row['name']}")
print()

visible_ids = {c["id"] for c in m.get_visible_categories(user)}
articles = [a for a in m.get_articles_by_tag(tid) if a["category_id"] in visible_ids]

if not articles:
    print("`F777No articles with this tag.`f")
for art in articles:
    cat = m.get_category(art["category_id"])
    print(f"{m.category_badge(cat)}  `[{art['title']}`{m.page_path}/article.mu`id={art['id']}|session={token}]`f")
    print(f"`F777by {m.author_display(art)}  ·  {m.fmt_time(art['published_at'])}`f")
    print()

m.print_footer()
