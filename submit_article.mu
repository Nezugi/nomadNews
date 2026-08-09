#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.require_login(token)

m.print_header()
print(m.nav_bar(user, token))

if m.mirror_is_enabled():
    print()
    m.error("This is a read-only mirror. Article submission is disabled here.")
    m.print_footer()
    sys.exit()

lxmf_bot_address = m.get_setting("lxmf_bot_address", "")

def print_lxmf_hint():
    if not lxmf_bot_address:
        return
    print()
    print(">>Or Submit via LXMF")
    print(f"`F777Send a message to:`f {m.lxmf_link(lxmf_bot_address)}")
    print("`F777Format: `f`F4afCategory/-/Title/-/Article text/-/Sources`f")

if not m.can_submit_article(user):
    print()
    m.error("You don't have permission to submit articles.")
    print_lxmf_hint()
    m.print_footer()
    sys.exit()

visible_cats = m.get_visible_categories(user)
category_id  = os.environ.get("var_category", "").strip()
action       = os.environ.get("var_action", "")

def nav_link(extra=""):
    sep = "|" if extra else ""
    return f"{m.page_path}/submit_article.mu`{extra}{sep}session={token}"

# ─── Step 1: pick category ────────────────────────────────────────────────
if not category_id:
    print()
    print(">>Category")
    for c in visible_cats:
        cid_opt = c["id"]
        print(f"{m.category_badge(c)}  `[choose`{nav_link(f'category={cid_opt}')}]")
    print_lxmf_hint()
    print()
    m.print_footer()
    sys.exit()

if not any(str(c["id"]) == category_id for c in visible_cats):
    m.error("Invalid category.")
    m.print_footer()
    sys.exit()

# ─── Step 2: form + submit ──────────────────────────────────────────────────
error = ""
if action == "submit":
    title   = os.environ.get("field_title", "").strip()
    teaser  = os.environ.get("field_teaser", "").strip()
    body    = os.environ.get("field_body", "").strip()
    sources = os.environ.get("field_sources", "").strip()
    tags_raw = os.environ.get("field_tags", "").strip()
    tags = [t for t in tags_raw.split(",")] if tags_raw else []

    if not title:
        error = "Title is required."
    elif not body:
        error = "Body text is required."
    elif not m.article_rate_ok(user["id"]):
        error = "You're submitting too fast. Please wait a few minutes before submitting another article."
    else:
        cid = int(category_id)
        aid = m.create_article(cid, title, teaser, body, sources, "self",
                                "", user["id"], None, tags, auto_publish=False)
        m.record_article_action(user["id"])
        m.print_header()
        print(m.nav_bar(user, token))
        print()
        m.success("Article submitted for review. An editor will review it before publication.")
        m.print_footer()
        sys.exit()

cat = m.get_category(int(category_id))
print()
print(f"Category: {m.category_badge(cat)}  `[change`{nav_link('')}]")
print()

if error:
    print(f"`Ff55{error}`f")
    print()

print("*Title:")
print("`B333`<50|title`>`b")
print()

print("Teaser (short summary shown in listings):")
print("`B333`<50|teaser`>`b")
print()

print("*Body:")
print("`B333`<60|body`>`b")
print()

print("Sources (one per line):")
print("`B333`<60|sources`>`b")
print()

print("Tags (comma-separated, optional):")
print("`B333`<40|tags`>`b")
print()

print(f"`[Submit for Review`{m.page_path}/submit_article.mu`*|action=submit|category={category_id}|session={token}]")
print()

m.print_footer()
