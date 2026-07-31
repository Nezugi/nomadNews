#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.get_session_user(token)

m.print_header("Categories")
print(m.nav_bar(user, token))
print()

for cat in m.get_visible_categories(user):
    print(f"{m.category_badge(cat)}  `[view`{m.page_path}/category.mu`id={cat['id']}|session={token}]")
    if cat["description"]:
        print(f"`F777{cat['description']}`f")
    print()

m.print_footer()
