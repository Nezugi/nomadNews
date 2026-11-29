#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.require_login(token)

m.print_header()
print(m.nav_bar(user, token))

mod_cats = [c for c in m.get_categories() if m.can_moderate_comments(user, c["id"])]

if not mod_cats:
    print()
    m.error("You don't have comment moderation rights in any category.")
    m.print_footer()
    sys.exit()

action = os.environ.get("var_action", "")
if action == "delete":
    cid = m.safe_int(os.environ.get("var_cid", "0"))
    target = m.get_comment(cid)
    if target:
        art = m.get_article(target["article_id"])
        if art and m.can_moderate_comments(user, art["category_id"]):
            m.delete_comment(cid)
            m.success("Comment deleted.")

print()
print(">>Recent Comments")
found = False
for cat in mod_cats:
    for c in m.get_recent_comments(category_id=cat["id"], limit=50):
        found = True
        author = m.get_user_by_id(c["user_id"])
        print()
        print(f"{m.category_badge(cat)}  in `!{m.mu(c['article_title'])}`!  "
              f"`[view`{m.page_path}/article.mu`id={c['article_id']}|session={token}]")
        print(f"`F777{m.mu(author['username']) if author else '?'}  ·  {m.fmt_time(c['created_at'])}`f")
        for line in m.mu_lines(c["body"]):
            print(line)
        print(f"`[Delete`{m.page_path}/moderate_comments.mu`action=delete|cid={c['id']}|session={token}]")

if not found:
    print("`F777No comments in your moderated categories yet.`f")

m.print_footer()
