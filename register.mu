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
username    = os.environ.get("field_username", "").strip()[:32]
username_id = os.environ.get("field_username_id", "").strip()[:32]
pass_in     = os.environ.get("field_password", "").strip()
pass2_in    = os.environ.get("field_password2", "").strip()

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

# ── Handle: Register with password ───────────────────────────────────────────
if action == "reg_password":
    try:
        if not username:
            raise ValueError("Username must not be empty.")
        if len(username) < 3:
            raise ValueError("Username must be at least 3 characters.")
        if len(pass_in) < 6:
            raise ValueError("Password must be at least 6 characters.")
        if pass_in != pass2_in:
            raise ValueError("Passwords do not match.")
        if not m.register_rate_ok(remote_id if has_id else ""):
            raise ValueError("Too many registrations right now. Please try again in a bit.")
        if m.users_at_capacity():
            raise ValueError("Registration is temporarily closed — the site has reached its configured user limit.")
        if m.get_user_by_name(username):
            raise ValueError("Username already taken.")
        uid = m.create_user(username, pass_in)
        if not uid:
            raise ValueError("Registration failed.")
        m.record_register_action(remote_id if has_id else "")
        new_token = m.create_session(uid)
        m.success("Account created! You are now logged in.")
        print(m.nav_bar(m.get_user_by_id(uid), new_token))
        m.print_footer()
        exit()
    except ValueError as e:
        m.error(str(e))

print()
print(">Register")
print()

if has_id:
    m.notice("Your node identity was detected.")
    print()
    print(">>Register with Node Identity")
    print()
    print("Just pick a username — no password needed.")
    print("You will be logged in automatically on this node.")
    print()
    print("Username")
    print("`B333`<32|username_id`>`b")
    print()
    print(f"`[Register with Identity`{m.page_path}/register.mu`*|action=reg_identity]")
    print()
    print("-")
    print()
    print(">>Or: Register with Password")
    print()
    print("Use this if you also want to log in from other devices.")
else:
    print("`F777No node identity detected.`f")
    print("`F555Enable 'Identify to Nodes' in NomadNet settings for passwordless login.`f")
    print()
    print(">>New Account")

print()
print("Username")
print("`B333`<32|username`>`b")
print("Password")
print("`B333`<!32|password`>`b")
print("Confirm Password")
print("`B333`<!32|password2`>`b")
print()
print(f"`[Register`{m.page_path}/register.mu`*|action=reg_password]")
print()
print(f"`F777Already have an account?`f  `[Login`{m.page_path}/login.mu]")
print(m.nav_bar(None))
m.print_footer()
