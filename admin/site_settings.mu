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
print(f">{m.mu(m.site_name)} — Site Settings")
print(m.nav_bar(user, token, back_url=back))

if action == "save":
    name = m.form_text(os.environ.get("field_site_name", "")).strip()[:40]
    desc = m.form_text(os.environ.get("field_site_description", "")).strip()[:150]
    if not name:
        m.error("Site name must not be empty.")
    else:
        m.set_setting("site_name", m.escape_micron(name))
        m.set_setting("site_description", m.escape_micron(desc))
        m.success("Site settings updated. Takes effect immediately on the next page load.")

print()
print("Site Name:")
print(f"`B333`<40|site_name`{m.mu_field(m.site_name)}>`b")
print("Site Description:")
print(f"`B333`<50|site_description`{m.mu_field(m.site_description)}>`b")
print()
print(f"`[Save`{m.page_path}/admin/site_settings.mu`*|action=save|session={token}]")

m.print_footer()
