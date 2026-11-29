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
    print(f">>{m.breaking_badge()}")
    for art in breaking:
        blurb = art["breaking_headline"] or art["teaser"]
        print(f"`Ff55●`f `[{m.mu_label(art['title'])}`{m.page_path}/article.mu`id={art['id']}|session={token}]  "
              f"`F777{m.mu(blurb)}`f")

# ─── Pinned articles ─────────────────────────────────────────────────────────
pinned = [a for a in m.get_pinned_articles() if a["category_id"] in visible_ids]
if pinned:
    print()
    print(">>Pinned")
    for art in pinned:
        cat = m.get_category(art["category_id"])
        print(f"`F4af📌`f {m.category_badge(cat)}  `[{m.mu_label(art['title'])}`{m.page_path}/article.mu`id={art['id']}|session={token}]`f{m.new_badge(art['published_at'])}")
        if art["teaser"]:
            print(f"`F777{m.mu(art['teaser'])}`f")
        print()

pinned_ids = {a["id"] for a in pinned}

# ─── Newest News ──────────────────────────────────────────────────────────────
print()
print(">>Newest News")
newest = m.get_latest_articles(list(visible_ids), limit=2)
if not newest:
    print("`F777No articles yet.`f")
for art in newest:
    cat = m.get_category(art["category_id"])
    pin_tag = " `F4af📌`f" if art["id"] in pinned_ids else ""
    print(f"{m.category_badge(cat)}  `[{m.mu_label(art['title'])}`{m.page_path}/article.mu`id={art['id']}|session={token}]`f{pin_tag}{m.new_badge(art['published_at'])}")
    if art["teaser"]:
        print(f"`F777{m.mu(art['teaser'])}`f")
    print(f"`F777({art['views']} views)`f")
    print()

# ─── Latest per category ──────────────────────────────────────────────────────
print()
print(">>By Category")
any_category_articles = False
for cat in m.get_visible_categories(user):
    cat_articles = m.get_articles(category_id=cat["id"], status="published", limit=1)
    if not cat_articles:
        continue
    any_category_articles = True
    print()
    print(m.category_badge(cat))
    for art in cat_articles:
        pin_tag = " `F4af📌`f" if art["id"] in pinned_ids else ""
        print(f"`[{m.mu_label(art['title'])}`{m.page_path}/article.mu`id={art['id']}|session={token}]`f{pin_tag}{m.new_badge(art['published_at'])}  "
              f"`F777({art['views']} views)`f")
        if art["teaser"]:
            print(f"`F777{m.mu(art['teaser'])}`f")

if not any_category_articles:
    print("`F777No articles yet.`f")

m.print_footer()
