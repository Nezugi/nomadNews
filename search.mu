#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.get_session_user(token)

m.print_header("Search")
print(m.nav_bar(user, token))
print()

query = os.environ.get("field_query", "").strip()

print("Search articles (title, body, tags):")
print(f"`B333`<40|query`{query}>`b")
print(f"`[Search`{m.page_path}/search.mu`*|session={token}]")
print()

if query:
    results = m.search_articles(user, query)
    print(f">>Results for \"{query}\"")
    print()
    if not results:
        print("`F777No matches.`f")
    for art in results:
        cat = m.get_category(art["category_id"])
        print(f"{m.category_badge(cat)}  `[{art['title']}`{m.page_path}/article.mu`id={art['id']}|session={token}]`f")
        print(f"`F777by {m.author_display(art)}  ·  {m.fmt_time(art['published_at'])}`f")
        print()

m.print_footer()
