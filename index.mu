#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.get_session_user(token)

m.print_header()
print(m.nav_bar(user, token))

visible_ids = {c["id"] for c in m.get_visible_categories(user)}

# ─── Breaking News bar ───────────────────────────────────────────────────────
breaking = [a for a in m.get_active_breaking_news() if a["category_id"] in visible_ids]
if breaking:
    print()
    print(">>`Ff55BREAKING NEWS`f")
    for art in breaking:
        print(f"`Ff55●`f `[{art['title']}`{m.page_path}/article.mu`id={art['id']}|session={token}]  "
              f"`F777{art['teaser']}`f")

# ─── Pinned articles ─────────────────────────────────────────────────────────
pinned = [a for a in m.get_pinned_articles() if a["category_id"] in visible_ids]
if pinned:
    print()
    print(">>Pinned")
    for art in pinned:
        cat = m.get_category(art["category_id"])
        print(f"`F4af📌`f {m.category_badge(cat)}  `[{art['title']}`{m.page_path}/article.mu`id={art['id']}|session={token}]`f{m.new_badge(art['published_at'])}")
        if art["teaser"]:
            print(f"`F777{art['teaser']}`f")
        print()

# ─── Recent articles, grouped by day, most-viewed first within each day ──────
print()
print(">>Latest")
all_articles = [a for a in m.get_articles(status="published", limit=300) if a["category_id"] in visible_ids]
pinned_ids = {a["id"] for a in pinned}

def day_of(a):
    return (a["published_at"] or a["created_at"] or "")[:10]

by_day = {}
for a in all_articles:
    by_day.setdefault(day_of(a), []).append(a)
for day in sorted(by_day.keys(), reverse=True):
    day_articles = sorted(by_day[day], key=lambda a: a["views"], reverse=True)
    print()
    print(f"`F555{m.fmt_date(day + 'T00:00')}`f")
    for art in day_articles:
        cat = m.get_category(art["category_id"])
        pin_tag = " `F4af📌`f" if art["id"] in pinned_ids else ""
        print(f"{m.category_badge(cat)}  `[{art['title']}`{m.page_path}/article.mu`id={art['id']}|session={token}]`f{pin_tag}{m.new_badge(art['published_at'])}")
        if art["teaser"]:
            print(f"`F777{art['teaser']}`f")
        print(f"`F777({art['views']} views)`f")
        print()

if not all_articles:
    print("`F777No articles yet.`f")

m.print_footer()
