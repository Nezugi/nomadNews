#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main as m

print("#!c=0")
token  = os.environ.get("var_session", "")
user   = m.require_admin(token)
action = os.environ.get("var_action", "")

back = f"{m.page_path}/admin/admin.mu`session={token}"
print(f">{m.mu(m.site_name)} — Default Rights for New Users")
print(m.nav_bar(user, token, back_url=back))

FIELDS = [
    ("comment", "default_can_comment",        "Write comments"),
    ("vote",    "default_can_vote",           "Vote on comments"),
    ("submit",  "default_can_submit_article", "Submit articles for review"),
    ("list",    "default_can_create_list",    "Create reading lists"),
]

if action == "toggle":
    key = os.environ.get("var_field", "")
    setting_map = {k: s for k, s, _ in FIELDS}
    if key in setting_map:
        current = m.get_setting(setting_map[key], "0")
        m.set_setting(setting_map[key], "0" if current == "1" else "1")
        m.success("Default updated. Applies to newly registered users only.")

print()
print(">>Rights new users get automatically")
print("`F777These apply the moment someone registers — changing them here has no")
print("effect on existing accounts, use Editor Permissions for those.`f")
print()
for key, setting_key, label in FIELDS:
    granted = m.get_setting(setting_key, "0") == "1"
    mark = "`F1a6[x]`f" if granted else "`F777[ ]`f"
    toggle_label = "Revoke" if granted else "Grant"
    print(f"{mark} {label}  `[{toggle_label}`{m.page_path}/admin/default_permissions.mu`action=toggle|field={key}|session={token}]")

print()
m.print_footer()
