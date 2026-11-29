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
    m.error("This is a read-only mirror. Writing articles is disabled here.")
    m.print_footer()
    sys.exit()

writable_cats = [c for c in m.get_categories() if m.can_write(user, c["id"])]

if not writable_cats:
    print()
    m.error("You don't have write access to any category yet.")
    print(f"`[Apply to become an editor`{m.page_path}/apply_editor.mu`session={token}]")
    m.print_footer()
    sys.exit()

category_id = os.environ.get("var_category", "").strip()
author_mode = os.environ.get("var_author", "").strip()
if author_mode not in ("self", "other"):
    author_mode = ""          # anything else: ask again (step 2)
action      = os.environ.get("var_action", "")

def nav_link(extra=""):
    sep = "|" if extra else ""
    return f"{m.page_path}/write_article.mu`{extra}{sep}session={token}"

# ─── Step 1: pick category ────────────────────────────────────────────────
if not category_id:
    print()
    print(">>Category")
    for c in writable_cats:
        cid_opt = c["id"]
        print(f"{m.category_badge(c)}  `[choose`{nav_link(f'category={cid_opt}')}]")
    print()
    m.print_footer()
    sys.exit()

if not any(str(c["id"]) == category_id for c in writable_cats):
    m.error("You don't have write access to that category.")
    m.print_footer()
    sys.exit()

# ─── Step 2: pick author mode ─────────────────────────────────────────────
if not author_mode:
    cat = m.get_category(int(category_id))
    print()
    print(f"Category: {m.category_badge(cat)}  `[change`{nav_link('')}]")
    print()
    print(">>Author")
    print(f"`[I am the author`{nav_link(f'category={category_id}|author=self')}]")
    print(f"`[Someone else is the author`{nav_link(f'category={category_id}|author=other')}]")
    print()
    m.print_footer()
    sys.exit()

# ─── Step 3: form + submit ─────────────────────────────────────────────────
error = ""
if action == "submit":
    title   = os.environ.get("field_title", "").strip()
    teaser  = os.environ.get("field_teaser", "").strip()
    body    = os.environ.get("field_body", "").strip()
    sources = os.environ.get("field_sources", "").strip()
    author_name = os.environ.get("field_author_name", "").strip() if author_mode == "other" else ""
    tags_raw = os.environ.get("field_tags", "").strip()
    schedule_raw = os.environ.get("field_publish_at", "").strip()
    tags = [t for t in tags_raw.split(",")] if tags_raw else []

    if not title:
        error = "Title is required."
    elif not body:
        error = "Body text is required."
    elif author_mode == "other" and not author_name:
        error = "Please name the author."
    elif not m.article_rate_ok(user["id"]):
        error = "You're publishing too fast. Please wait a few minutes before submitting another article."
    else:
        publish_at = m.parse_dt_field(schedule_raw)
        cid = int(category_id)
        auto_pub = m.can_publish(user, cid)
        aid = m.create_article(cid, title, teaser, body, sources, author_mode,
                                author_name, user["id"], publish_at, tags, auto_pub)
        m.record_article_action(user["id"])
        art = m.get_article(aid)
        m.print_header()
        print(m.nav_bar(user, token))
        print()
        if art["status"] == "published":
            m.success("Article published.")
            print(f"`[View Article`{m.page_path}/article.mu`id={aid}|session={token}]")
        elif art["status"] == "scheduled":
            m.success(f"Article approved and scheduled for {m.fmt_time(art['publish_at'])}.")
        else:
            m.success("Article submitted for review.")
        m.print_footer()
        sys.exit()

cat = m.get_category(int(category_id))
print()
print(f"Category: {m.category_badge(cat)}  `[change`{nav_link('')}]")
print(f"Author: `!{'Myself' if author_mode == 'self' else 'Someone else'}`!  "
      f"`[change`{nav_link(f'category={category_id}')}]")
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

if author_mode == "other":
    print("*Author Name:")
    print("`B333`<40|author_name`>`b")
    print()

print("Sources (one per line):")
print("`B333`<60|sources`>`b")
print()

print("Tags (comma-separated, optional):")
print("`B333`<40|tags`>`b")
print()

if m.can_publish(user, int(category_id)):
    print("Schedule for later (optional, 'YYYY-MM-DD HH:MM', leave blank to publish now):")
    print("`B333`<20|publish_at`>`b")
    print()
    submit_label = "Publish"
else:
    print("`F777Your articles require approval before publication.`f")
    print()
    submit_label = "Submit for Review"

print(f"`[{submit_label}`{m.page_path}/write_article.mu`*|action=submit|category={category_id}|author={author_mode}|session={token}]")
print()

m.print_footer()
