#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.get_session_user(token)

m.print_header("Editors")
print(m.nav_bar(user, token))
print()

if user:
    print(f"`[Become an Editor`{m.page_path}/apply_editor.mu`session={token}]")
    print()

PER_PAGE = 10
page_s = os.environ.get("var_page", "")
page = int(page_s) if page_s.isdigit() and int(page_s) > 0 else 1

total = m.count_editors()
total_pages = max(1, -(-total // PER_PAGE))  # ceil division
page = min(page, total_pages)
offset = (page - 1) * PER_PAGE

editors = m.get_editors_page(limit=PER_PAGE, offset=offset)
if not editors:
    print("`F777No editors yet.`f")

for ed in editors:
    title = ed["editor_title"] if ed["editor_title"] else ed["username"]
    print(f">>`!{m.mu(title)}`!")
    if ed["editor_title"]:
        print(f"`F777@{m.mu(ed['username'])}`f")
    print(f"`[View Profile`{m.page_path}/profile.mu`uid={ed['id']}|session={token}]")

    # Same visibility rule as profile.mu: restricted categories' names and
    # article titles only for viewers who may see those categories.
    cats = [c for c in m.get_editor_categories(ed) if m.can_see_category(user, c)]
    if cats:
        print(f"`F777Editor for: {m.mu(', '.join(c['name'] for c in cats))}`f")

    con = m.get_db()
    articles = con.execute("""
        SELECT * FROM articles WHERE submitted_by=? AND author_mode='self' AND status='published'
        ORDER BY published_at DESC LIMIT 10
    """, (ed["id"],)).fetchall()
    con.close()
    articles = [a for a in articles if m.can_see_category(user, m.get_category(a["category_id"]))]

    if articles:
        for art in articles:
            cat = m.get_category(art["category_id"])
            print(f"{m.category_badge(cat)}  `[{m.mu_label(art['title'])}`{m.page_path}/article.mu`id={art['id']}|session={token}]`f")
    else:
        print("`F777No published articles yet.`f")
    print()

if total_pages > 1:
    nav_links = []
    if page > 1:
        nav_links.append(f"`[<- Prev`{m.page_path}/editors.mu`page={page - 1}|session={token}]")
    nav_links.append(f"`F777Page {page} / {total_pages}`f")
    if page < total_pages:
        nav_links.append(f"`[Next ->`{m.page_path}/editors.mu`page={page + 1}|session={token}]")
    print("  ".join(nav_links))
    print()

m.print_footer()
