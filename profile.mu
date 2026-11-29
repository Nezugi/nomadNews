#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.get_session_user(token)

uid_s = os.environ.get("var_uid", "")
uid   = int(uid_s) if uid_s.isdigit() else 0
profile_user = m.get_user_by_id(uid) if uid else None

m.print_header()
print(m.nav_bar(user, token))

if not profile_user:
    print()
    m.error("User not found.")
    m.print_footer()
    sys.exit()

is_self = user and user["id"] == profile_user["id"]
action  = os.environ.get("var_action", "")

if is_self and action == "save":
    display_name = os.environ.get("field_display_name", "").strip()
    bio          = os.environ.get("field_bio", "").strip()
    lxmf         = os.environ.get("field_lxmf", "").strip()
    m.update_profile(profile_user["id"], display_name, bio, lxmf)
    profile_user = m.get_user_by_id(profile_user["id"])
    m.success("Profile updated.")

print()
title = profile_user["editor_title"] if profile_user["editor_title"] else profile_user["username"]
print(f">>`!{title}`!")
if profile_user["editor_title"]:
    print(f"`F777@{profile_user['username']}`f")
print()

if profile_user["bio"]:
    print(profile_user["bio"])
    print()

if profile_user["lxmf_address"]:
    print(f"`F4afLXMF:`f {m.lxmf_link(profile_user['lxmf_address'])}")
    print()

# Only categories / articles the VIEWER may see — a profile must not reveal
# restricted categories' names or article titles to outsiders.
editor_cats = [c for c in m.get_editor_categories(profile_user) if m.can_see_category(user, c)]
if editor_cats:
    print(f"`F777Editor for: {', '.join(c['name'] for c in editor_cats)}`f")
    print()

print(">>Published Articles")
con = m.get_db()
articles = con.execute("""
    SELECT * FROM articles WHERE submitted_by=? AND author_mode='self' AND status='published'
    ORDER BY published_at DESC LIMIT 50
""", (profile_user["id"],)).fetchall()
con.close()
articles = [a for a in articles if m.can_see_category(user, m.get_category(a["category_id"]))]
if not articles:
    print("`F777No published articles yet.`f")
for art in articles:
    cat = m.get_category(art["category_id"])
    print(f"{m.category_badge(cat)}  `[{art['title']}`{m.page_path}/article.mu`id={art['id']}|session={token}]`f")

if is_self:
    print()
    print(">>Edit Profile")
    print("Display Name:")
    print(f"`B333`<40|display_name`{profile_user['display_name']}>`b")
    print("Bio:")
    print(f"`B333`<50|bio`{profile_user['bio']}>`b")
    print("LXMF Address (optional, shown publicly if set):")
    print(f"`B333`<32|lxmf`{profile_user['lxmf_address']}>`b")
    print(f"`[Save`{m.page_path}/profile.mu`*|uid={profile_user['id']}|action=save|session={token}]")

m.print_footer()
