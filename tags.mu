#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.get_session_user(token)

m.print_header("Tags")
print(m.nav_bar(user, token))
print()

tags = [t for t in m.get_all_tags() if t["article_count"] > 0]
if not tags:
    print("`F777No tags yet.`f")
for t in tags:
    print(f"`[#{t['name']}`{m.page_path}/tag.mu`id={t['id']}|session={token}]  `F777({t['article_count']})`f")

m.print_footer()
