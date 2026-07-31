#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token   = os.environ.get("var_session", "")
user    = m.get_session_user(token)
preview = os.environ.get("var_preview", "") == "1"

aid_s = os.environ.get("var_id", "")
aid   = int(aid_s) if aid_s.isdigit() else 0
art   = m.get_article(aid) if aid else None

m.print_header()
print(m.nav_bar(user, token))

if not art:
    print()
    m.error("Article not found.")
    m.print_footer()
    sys.exit()

cat = m.get_category(art["category_id"])

if not m.can_see_category(user, cat):
    print()
    m.error("You don't have access to this category.")
    m.print_footer()
    sys.exit()

is_reviewer = user and m.can_publish(user, cat["id"])
is_owner    = user and art["submitted_by"] == user["id"]

if art["status"] != "published" and not (preview and (is_reviewer or is_owner)):
    print()
    m.error("This article is not available.")
    m.print_footer()
    sys.exit()

if art["status"] == "published":
    remote_id = m.get_remote_identity()
    if m.is_valid_identity(remote_id):
        viewer_key = remote_id
    elif user:
        viewer_key = f"u{user['id']}"
    else:
        viewer_key = "anon"
    m.record_view(aid, viewer_key)
    art = m.get_article(aid)

print()
if art["status"] != "published":
    print(f"`Fca4[PREVIEW — status: {art['status']}]`f")
    print()

print(f"{m.category_badge(cat)}")
print(f">>`!{art['title']}`!")
if art["is_breaking"]:
    print("`Ff55BREAKING NEWS`f")
print()
if art["author_mode"] == "self":
    submitter = m.get_user_by_id(art["submitted_by"])
    byline = m.profile_link(m.author_display(art), submitter["id"], token) if submitter else m.author_display(art)
else:
    byline = art["author_name"]
print(f"`F777By `f{byline}`F777  ·  {m.fmt_time(art['published_at'] or art['created_at'])}  ·  {art['views']} views`f")
print()

if art["teaser"]:
    print(f"`!{art['teaser']}`!")
    print()

for line in art["body"].split("\n"):
    print(line)
print()

tags = m.get_article_tags(aid)
if tags:
    print(" ".join(f"`[#{t['name']}`{m.page_path}/tag.mu`id={t['id']}|session={token}]" for t in tags))
    print()

if art["sources"]:
    print(">>Sources")
    for line in art["sources"].split("\n"):
        if line.strip():
            print(f"`F777{line}`f")
    print()

can_edit = user and ((is_owner and m.can_edit_own(user, cat["id"])) or m.can_edit_others(user, cat["id"]))
if can_edit:
    print(f"`[Edit`{m.page_path}/edit_article.mu`id={aid}|session={token}]")
    print()

m.print_footer()
