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

visible_ids = {c["id"] for c in m.get_visible_categories(user)}
articles = [a for a in m.get_articles_by_tag(tid) if a["category_id"] in visible_ids] if tag_row else []

# A tag without any article this viewer may see is treated as not existing
# — otherwise enumerating tag ids revealed the names of tags used only in
# restricted categories or on unpublished submissions.
if not tag_row or not articles:
    print()
    m.error("Tag not found.")
    m.print_footer()
    sys.exit()

print()
print(f">>#{m.mu(tag_row['name'])}")
print()

for art in articles:
    cat = m.get_category(art["category_id"])
    print(f"{m.category_badge(cat)}  `[{m.mu_label(art['title'])}`{m.page_path}/article.mu`id={art['id']}|session={token}]`f")
    print(f"`F777by {m.mu(m.author_display(art))}  ·  {m.fmt_time(art['published_at'])}`f")
    print()

m.print_footer()
