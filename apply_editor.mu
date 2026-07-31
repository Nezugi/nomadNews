#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.require_login(token)

m.print_header()
print(m.nav_bar(user, token))

category_id = os.environ.get("var_category", "").strip()
action      = os.environ.get("var_action", "")
visible_cats = m.get_visible_categories(user)

def nav_link(extra=""):
    sep = "|" if extra else ""
    return f"{m.page_path}/apply_editor.mu`{extra}{sep}session={token}"

if not category_id:
    print()
    print(">>Apply to become an editor")
    print("Pick the category you'd like to write for:")
    print()
    for c in visible_cats:
        cid_opt = c["id"]
        already = m.can_write(user, c["id"])
        pending = m.has_pending_application(user["id"], c["id"])
        tag = "  `F1a6(already an editor)`f" if already else ("  `F777(application pending)`f" if pending else "")
        print(f"{m.category_badge(c)}{tag}  `[choose`{nav_link(f'category={cid_opt}')}]")
    print()
    m.print_footer()
    sys.exit()

cat = next((c for c in visible_cats if str(c["id"]) == category_id), None)
if not cat:
    m.error("Invalid category.")
    m.print_footer()
    sys.exit()

if m.can_write(user, cat["id"]):
    print()
    m.notice("You're already an editor for this category.")
    m.print_footer()
    sys.exit()

if m.has_pending_application(user["id"], cat["id"]):
    print()
    m.notice("You already have a pending application for this category.")
    m.print_footer()
    sys.exit()

if action == "apply":
    message = os.environ.get("field_message", "").strip()
    m.create_application(user["id"], cat["id"], message)
    print()
    m.success("Application submitted.")
    m.print_footer()
    sys.exit()

print()
print(f"Category: {m.category_badge(cat)}")
print()
print("Why would you like to write for this category? (optional)")
print("`B333`<50|message`>`b")
print()
print(f"`[Apply`{m.page_path}/apply_editor.mu`*|action=apply|category={category_id}|session={token}]")
print()

m.print_footer()
