#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.require_login(token)

m.print_header()
print(m.nav_bar(user, token))

if not m.can_create_list(user):
    print()
    m.error("You don't have permission to create reading lists.")
    m.print_footer()
    sys.exit()

action = os.environ.get("var_action", "")
if action == "create":
    name = os.environ.get("field_name", "").strip()
    if not name:
        m.error("Name is required.")
    else:
        m.create_list(user["id"], name)
        m.success("List created.")

if action == "delete":
    lid = m.safe_int(os.environ.get("var_lid", "0"))
    lst = m.get_list(lid)
    if lst and lst["user_id"] == user["id"]:
        m.delete_list(lid)
        m.success("List deleted.")

print()
print(">>My Lists")
lists = m.get_user_lists(user["id"])
if not lists:
    print("`F777You haven't created any lists yet.`f")
for lst in lists:
    count = len(m.get_list_items(lst["id"]))
    print(f"`[{m.mu_label(lst['name'])}`{m.page_path}/list.mu`id={lst['id']}|session={token}]`f  `F777({count} articles)`f  "
          f"`[Delete`{m.page_path}/my_lists.mu`action=delete|lid={lst['id']}|session={token}]")

print()
print(">>New List")
print("Name:")
print("`B333`<40|name`>`b")
print(f"`[Create`{m.page_path}/my_lists.mu`*|action=create|session={token}]")

m.print_footer()
