#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.require_login(token)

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

is_owner        = art["submitted_by"] == user["id"]
can_edit        = (is_owner and m.can_edit_own(user, art["category_id"])) or m.can_edit_others(user, art["category_id"])
can_withdraw    = m.can_delete_article(user, art["category_id"])
can_toggle_breaking = m.can_breaking_news(user, art["category_id"])
can_toggle_pin  = m.can_publish(user, art["category_id"])

if not (can_edit or can_withdraw or can_toggle_breaking or can_toggle_pin):
    print()
    m.error("You don't have any editorial rights on this article.")
    m.print_footer()
    sys.exit()

action = os.environ.get("var_action", "")

if action == "save" and can_edit:
    # Prefilled fields carry > and line breaks as › and ⏎ (see m.mu_field);
    # form_text() restores them, so editing no longer truncates content.
    title   = m.form_text(os.environ.get("field_title", "")).strip()
    teaser  = m.form_text(os.environ.get("field_teaser", "")).strip()
    body    = m.form_text(os.environ.get("field_body", ""), multiline=True).strip()
    sources = m.form_text(os.environ.get("field_sources", ""), multiline=True).strip()
    author_mode = os.environ.get("var_author", art["author_mode"])
    if author_mode not in ("self", "other"):
        author_mode = art["author_mode"]
    # The form had no author-name field, so saving an article written for
    # someone else ('other') always wiped the byline; it is prefilled now.
    author_name = m.form_text(os.environ.get("field_author_name", "")).strip() if author_mode == "other" else ""
    tags_raw = m.form_text(os.environ.get("field_tags", "")).strip()
    tags = [t for t in tags_raw.split(",")] if tags_raw else []

    if not title or not body:
        m.error("Title and body are required.")
    else:
        m.update_article(aid, title, teaser, body, sources, author_mode, author_name, tags, user["id"])
        m.success("Article updated.")
        print(f"`[View Article`{m.page_path}/article.mu`id={aid}|session={token}]")
        m.print_footer()
        sys.exit()

if action == "withdraw" and m.can_delete_article(user, art["category_id"]):
    reason = os.environ.get("field_reason", "").strip()
    m.withdraw_article(aid, user["id"], reason)
    m.success("Article withdrawn and moved to the withdrawn archive.")
    m.print_footer()
    sys.exit()

if action == "toggle_breaking" and m.can_breaking_news(user, art["category_id"]):
    if art["is_breaking"]:
        m.unset_breaking_news(aid)
        m.success("Removed from Breaking News.")
    else:
        headline = os.environ.get("field_breaking_headline", "").strip()
        m.set_breaking_news(aid, user["id"], headline)
        m.success("Marked as Breaking News.")
    art = m.get_article(aid)

PIN_MAX_DAYS = 30

if action == "pin" and m.can_publish(user, art["category_id"]):
    from datetime import datetime, timedelta
    days = os.environ.get("var_days", "1")
    try:
        days_i = int(days)
    except ValueError:
        days_i = 1
    # The page only offers 1/3/7 days, but the value comes from the link: an
    # unbounded number crashed the page (timedelta overflow) and a negative
    # one "pinned" into the past.
    days_i = max(1, min(days_i, PIN_MAX_DAYS))
    until = (datetime.utcnow() + timedelta(days=days_i)).strftime("%Y-%m-%dT%H:%M:%S")
    m.set_pinned(aid, until)
    m.success(f"Pinned for {days_i} day(s).")
    art = m.get_article(aid)

if action == "unpin" and m.can_publish(user, art["category_id"]):
    m.set_pinned(aid, None)
    m.success("Unpinned.")
    art = m.get_article(aid)

cat = m.get_category(art["category_id"])
tags_current = ", ".join(t["name"] for t in m.get_article_tags(aid))

print()
print(f"Category: {m.category_badge(cat)}")
print(f"Status: `!{art['status']}`!")
print()

if can_edit:
    print("*Title:")
    print(f"`B333`<50|title`{m.mu_field(art['title'])}>`b")
    print()

    print("Teaser:")
    print(f"`B333`<50|teaser`{m.mu_field(art['teaser'])}>`b")
    print()

    print("*Body:")
    print(f"`B333`<60|body`{m.mu_field(art['body'])}>`b")
    if "\n" in (art["body"] or ""):
        print("`F777Line breaks are shown as ⏎ — keep or add them where you want a new line.`f")
    print()

    print("Sources:")
    print(f"`B333`<60|sources`{m.mu_field(art['sources'])}>`b")
    print()

    print("Tags (comma-separated):")
    print(f"`B333`<40|tags`{m.mu_field(tags_current)}>`b")
    print()

    if art["author_mode"] == "other":
        print("Author name:")
        print(f"`B333`<40|author_name`{m.mu_field(art['author_name'])}>`b")
        print()

    print(f"`[Save`{m.page_path}/edit_article.mu`*|id={aid}|action=save|author={art['author_mode']}|session={token}]")
    print()
else:
    print(f"`!{m.mu(art['title'])}`!")
    print()

if art["status"] == "published":
    if m.can_delete_article(user, art["category_id"]):
        print(">>Withdraw")
        print("Reason:")
        print("`B333`<40|reason`>`b")
        print(f"`[Withdraw Article`{m.page_path}/edit_article.mu`*|id={aid}|action=withdraw|session={token}]")
        print()

    if m.can_breaking_news(user, art["category_id"]):
        if art["is_breaking"]:
            print(f"`[Remove from Breaking News`{m.page_path}/edit_article.mu`id={aid}|action=toggle_breaking|session={token}]")
        else:
            print(">>Mark as Breaking News")
            print("Short headline (shown on the homepage):")
            print("`B333`<50|breaking_headline`>`b")
            print(f"`[Mark as Breaking News`{m.page_path}/edit_article.mu`*|id={aid}|action=toggle_breaking|session={token}]")
        print()

    if m.can_publish(user, art["category_id"]):
        if art["pinned_until"]:
            print(f"`F1a6Pinned until {m.fmt_time(art['pinned_until'])}`f  "
                  f"`[Unpin`{m.page_path}/edit_article.mu`id={aid}|action=unpin|session={token}]")
        else:
            print(f"`[Pin for 1 day`{m.page_path}/edit_article.mu`id={aid}|action=pin|days=1|session={token}]  "
                  f"`[3 days`{m.page_path}/edit_article.mu`id={aid}|action=pin|days=3|session={token}]  "
                  f"`[7 days`{m.page_path}/edit_article.mu`id={aid}|action=pin|days=7|session={token}]")
        print()

m.print_footer()
