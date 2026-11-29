#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.get_session_user(token)

m.print_header("About")
print(m.nav_bar(user, token))

action = os.environ.get("var_action", "")
can_edit = user and m.can_edit_about(user)

if action == "save" and can_edit:
    content = m.form_text(os.environ.get("field_content", ""), multiline=True).strip()
    m.set_setting("about_content", m.escape_micron(content))
    m.success("About page updated.")

content = m.get_setting("about_content", "")

print()
if content:
    for line in m.mu_lines(content):
        print(line)
else:
    print("`F777This page hasn't been filled in yet.`f")
print()

if can_edit:
    print(">>Edit About Page")
    print(f"`B333`<60|content`{m.mu_field(content)}>`b")
    if "\n" in content:
        print("`F777Line breaks are shown as ⏎ — keep or add them where you want a new line.`f")
    print(f"`[Save`{m.page_path}/about.mu`*|action=save|session={token}]")
    print()

m.print_footer()
