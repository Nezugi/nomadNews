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

editors = m.get_all_editors()
if not editors:
    print("`F777No editors yet.`f")

for ed in editors:
    title = ed["editor_title"] if ed["editor_title"] else ed["username"]
    print(f">>`!{title}`!")
    if ed["editor_title"]:
        print(f"`F777@{ed['username']}`f")
    print(f"`[View Profile`{m.page_path}/profile.mu`uid={ed['id']}|session={token}]")

    cats = m.get_editor_categories(ed)
    if cats:
        print(f"`F777Editor for: {', '.join(c['name'] for c in cats)}`f")

    con = m.get_db()
    articles = con.execute("""
        SELECT * FROM articles WHERE submitted_by=? AND author_mode='self' AND status='published'
        ORDER BY published_at DESC LIMIT 10
    """, (ed["id"],)).fetchall()
    con.close()

    if articles:
        for art in articles:
            cat = m.get_category(art["category_id"])
            print(f"{m.category_badge(cat)}  `[{art['title']}`{m.page_path}/article.mu`id={art['id']}|session={token}]`f")
    else:
        print("`F777No published articles yet.`f")
    print()

m.print_footer()
