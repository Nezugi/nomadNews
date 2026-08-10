#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")

if m.get_session_user(token):
    m.print_header()
    m.notice("Already logged in.")
    print(m.nav_bar(m.get_session_user(token), token))
    exit()

remote_id = m.get_remote_identity()
has_id    = m.is_valid_identity(remote_id)

# ── Auto-login via identity ──────────────────────────────────────────────────
if has_id:
    id_user, id_token = m.login_by_identity(remote_id)
    if id_user:
        m.print_header()
        m.success(f"Signed in as {id_user['username']} via node identity.")
        print(m.nav_bar(id_user, id_token))
        m.print_footer()
        exit()

m.print_header()

if m.mirror_is_enabled():
    m.notice("This is a read-only mirror. Regular accounts have no special "
              "access here — this login exists only for the site's admin.")
    print()

if has_id:
    m.notice("Node identity detected, but not linked to any account.")
    print()
    print(f"`[Register with this identity`{m.page_path}/register.mu]")
else:
    print("`F777No login without a node identity — this site has no password login.`f")
    print("`F555Enable 'Identify to Nodes' in your NomadNet settings, then reopen this page.`f")

print()
print(m.nav_bar(None))
m.print_footer()
