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
    display_name = m.form_text(os.environ.get("field_display_name", "")).strip()
    bio          = m.form_text(os.environ.get("field_bio", ""), multiline=True).strip()
    m.update_profile(profile_user["id"], display_name, bio)
    profile_user = m.get_user_by_id(profile_user["id"])
    m.success("Profile updated.")

if is_self and action == "unlink_lxmf":
    m.unlink_lxmf_address(profile_user["id"])
    profile_user = m.get_user_by_id(profile_user["id"])
    m.success("LXMF address unlinked.")

print()
title = profile_user["editor_title"] if profile_user["editor_title"] else profile_user["username"]
print(f">>`!{m.mu(title)}`!")
if profile_user["editor_title"]:
    print(f"`F777@{m.mu(profile_user['username'])}`f")
print()

if profile_user["bio"]:
    print(m.mu_block(profile_user["bio"]))
    print()

# Only a verified (owner-proven) address is ever shown or used.
linked_address = m.verified_lxmf_address(profile_user)
if linked_address:
    print(f"`F4afLXMF:`f {m.lxmf_link(linked_address)}")
    print()

# Only categories / articles the VIEWER may see — a profile must not reveal
# restricted categories' names or article titles to outsiders.
editor_cats = [c for c in m.get_editor_categories(profile_user) if m.can_see_category(user, c)]
if editor_cats:
    print(f"`F777Editor for: {m.mu(', '.join(c['name'] for c in editor_cats))}`f")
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
    print(f"{m.category_badge(cat)}  `[{m.mu_label(art['title'])}`{m.page_path}/article.mu`id={art['id']}|session={token}]`f")

if is_self:
    print()
    print(">>Edit Profile")
    print("Display Name:")
    print(f"`B333`<40|display_name`{m.mu_field(profile_user['display_name'])}>`b")
    print("Bio:")
    print(f"`B333`<50|bio`{m.mu_field(profile_user['bio'])}>`b")
    print(f"`[Save`{m.page_path}/profile.mu`*|uid={profile_user['id']}|action=save|session={token}]")

    print()
    print(">>LXMF Address")
    if linked_address:
        print(f"Linked: {m.lxmf_link(linked_address)}  `F4a4(verified, shown publicly)`f")
        print(f"`[Unlink`{m.page_path}/profile.mu`uid={profile_user['id']}|action=unlink_lxmf|session={token}]")
    else:
        print("`F777None linked. A linked address lets you subscribe to categories here, gets your")
        print("`F777LXMF submissions credited to this account, and is needed for LXMF backups.`f")
        legacy = m.normalize_lxmf_address(profile_user["lxmf_address"])
        if legacy:
            print(f"`Fca4Previously entered, not verified (not used): {legacy}`f")
    code = m.get_lxmf_verify_code(profile_user["id"], renew=(action == "new_lxmf_code"))
    bot_address = m.get_setting("lxmf_bot_address", "")
    print()
    print("To link (or change) it, send this exact message from your LXMF client")
    if bot_address:
        print(f"to {m.lxmf_link(bot_address)}:")
    else:
        print("to the nomadNews LXMF bot (it isn't running yet — ask the admin):")
    print(f"`!VERIFY/-/{code}`!")
    print(f"`F777The address you send it from gets linked. The code is valid "
          f"{m.LXMF_VERIFY_CODE_TTL_HOURS} hours and works once.`f")
    print(f"`F777Keep it to yourself — whoever sends it links THEIR address to your account.`f")
    print(f"`[New code`{m.page_path}/profile.mu`uid={profile_user['id']}|action=new_lxmf_code|session={token}]")

m.print_footer()
