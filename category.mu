#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token  = os.environ.get("var_session", "")
user   = m.get_session_user(token)
action = os.environ.get("var_action", "")

cid_s = os.environ.get("var_id", "")
cid   = int(cid_s) if cid_s.isdigit() else 0
cat   = m.get_category(cid) if cid else None

action_ok, action_msg = None, ""
if action in ("web_subscribe", "web_unsubscribe") and user and cid:
    action_ok, action_msg = m.web_subscribe_toggle(user, cid, action == "web_subscribe")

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
if action_msg:
    (m.success if action_ok else m.error)(action_msg)
    print()
print(m.category_badge(cat))
if cat["description"]:
    print(f"`F777{m.mu(cat['description'])}`f")
if user and cat["visibility"] == "public":
    address = m.verified_lxmf_address(user)
    if not address:
        print("`F777Link your LXMF address on your profile to subscribe.`f")
    elif m.is_subscribed(address, cat["id"]):
        print(f"`[Unsubscribe`{m.page_path}/category.mu`id={cid}|action=web_unsubscribe|session={token}]")
    else:
        print(f"`[Subscribe`{m.page_path}/category.mu`id={cid}|action=web_subscribe|session={token}]")
print()

PER_PAGE = 5
page_s = os.environ.get("var_page", "")
page = int(page_s) if page_s.isdigit() and int(page_s) > 0 else 1

total = m.count_articles(category_id=cid, status="published")
total_pages = max(1, -(-total // PER_PAGE))  # ceil division
page = min(page, total_pages)
offset = (page - 1) * PER_PAGE

articles = m.get_articles(category_id=cid, status="published", limit=PER_PAGE, offset=offset)
pinned_ids = {a["id"] for a in m.get_pinned_articles()}
if not articles:
    print("`F777No articles in this category yet.`f")
for art in articles:
    pin_tag = " `F4af📌`f" if art["id"] in pinned_ids else ""
    breaking_tag = " " + m.breaking_badge("[BREAKING]") if art["is_breaking"] else ""
    print(f"`[{m.mu_label(art['title'])}`{m.page_path}/article.mu`id={art['id']}|session={token}]`f{pin_tag}{breaking_tag}{m.new_badge(art['published_at'])}")
    if art["teaser"]:
        print(f"`F777{m.mu(art['teaser'])}`f")
    print(f"`F777by {m.mu(m.author_display(art))}  ·  {m.fmt_time(art['published_at'])}  ·  {art['views']} views`f")
    print()

if total_pages > 1:
    nav_links = []
    if page > 1:
        nav_links.append(f"`[<- Prev`{m.page_path}/category.mu`id={cid}|page={page - 1}|session={token}]")
    nav_links.append(f"`F777Page {page} / {total_pages}`f")
    if page < total_pages:
        nav_links.append(f"`[Next ->`{m.page_path}/category.mu`id={cid}|page={page + 1}|session={token}]")
    print("  ".join(nav_links))
    print()

m.print_footer()
