#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")

if m.mirror_is_enabled():
    m.print_header()
    m.error("Registration is disabled on this read-only mirror.")
    print(m.nav_bar(None))
    m.print_footer()
    exit()

if m.get_session_user(token):
    m.print_header()
    m.notice("Already logged in.")
    print(m.nav_bar(m.get_session_user(token), token))
    exit()

action      = os.environ.get("var_action", "")
username_id = os.environ.get("field_username_id", "").strip()[:32]

remote_id = m.get_remote_identity()
has_id    = m.is_valid_identity(remote_id)

m.print_header()

# ── Handle: Register with identity ──────────────────────────────────────────
if action == "reg_identity":
    if not has_id:
        m.error("No valid identity detected. Enable 'Identify to Nodes' in your NomadNet settings.")
    elif not m.register_rate_ok(remote_id):
        m.error("Too many registrations right now. Please try again in a bit.")
    elif m.users_at_capacity():
        m.error("Registration is temporarily closed — the site has reached its configured user limit.")
    else:
        uid, err = m.register_user_identity(username_id, remote_id)
        if err:
            m.error(err)
        else:
            m.record_register_action(remote_id)
            new_token = m.create_session(uid)
            m.success(f"Account created! Welcome, {username_id}. You are signed in via your node identity.")
            print(m.nav_bar(m.get_user_by_id(uid), new_token))
            m.print_footer()
            exit()

print()
print(">Register")
print()

if has_id:
    m.notice("Your node identity was detected.")
    print(f"`F777Identity hash:`f {m.mu(remote_id)}")
    print()
    print(">>Register with Node Identity")
    print()
    print("Pick a username — no password needed, this site has no password")
    print("login. You will be signed in automatically whenever you browse")
    print("here with this same identity.")
    print()
    print("Username")
    print("`B333`<32|username_id`>`b")
    print()
    print(f"`[Register with Identity`{m.page_path}/register.mu`*|action=reg_identity]")
else:
    print("`F777No node identity detected — this site has no password login,")
    print("so registration needs one.`f")
    print("`F555Enable 'Identify to Nodes' in NomadNet settings, then reopen this page.`f")

print()
print(f"`F777Already have an account?`f  `[Login`{m.page_path}/login.mu]")
print(m.nav_bar(None))
m.print_footer()
