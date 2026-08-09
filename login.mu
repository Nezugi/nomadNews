#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as m

print("#!c=0")
token   = os.environ.get("var_session", "")
action  = os.environ.get("var_action", "")
user_in = os.environ.get("field_username", "")
pass_in = os.environ.get("field_password", "")

if m.get_session_user(token):
    m.print_header()
    m.notice("Already logged in.")
    print(m.nav_bar(m.get_session_user(token), token))
    exit()

remote_id = m.get_remote_identity()
has_id    = m.is_valid_identity(remote_id)

# ── Auto-login via identity ──────────────────────────────────────────────────
if has_id and action != "password":
    id_user, id_token = m.login_by_identity(remote_id)
    if id_user:
        m.print_header()
        m.success(f"Signed in as {id_user['username']} via node identity.")
        print(m.nav_bar(id_user, id_token))
        m.print_footer()
        exit()

# ── Handle password login submit ─────────────────────────────────────────────
login_error = ""
if action == "login":
    try:
        if not user_in or not pass_in:
            raise ValueError("Username and password are required.")
        if m.is_login_locked(user_in):
            raise ValueError(
                f"Too many failed attempts for this account. Try again in up to "
                f"{m.LOGIN_LOCKOUT_MINUTES} minutes."
            )
        db_user = m.get_user_by_name(user_in)
        if not db_user or not m.check_password(pass_in, db_user["pw_hash"], db_user["pw_salt"]):
            m.record_login_failure(user_in)
            raise ValueError("Invalid username or password.")
        m.clear_login_failures(user_in)
        new_token = m.create_session(db_user["id"])
        m.print_header()
        m.success(f"Welcome, {db_user['username']}!")
        print(m.nav_bar(db_user, new_token))
        m.print_footer()
        exit()
    except ValueError as e:
        login_error = str(e)

m.print_header()

if has_id and action != "password":
    m.notice("Node identity detected, but not linked to any account.")
    print()
    print(f"`[Register with this identity`{m.page_path}/register.mu]")
    print()
    print("-")
    print()

if login_error:
    m.error(login_error)
    print()

if m.mirror_is_enabled():
    m.notice("This is a read-only mirror. Regular accounts have no special "
              "access here — this login exists only for the site's admin.")
    print()

print(">>Password Login")
print("Username`B333`<32|username`>`b")
print("Password`B333`<!32|password`>`b")
print()
print(f"`[Sign In`{m.page_path}/login.mu`*|action=login]")
print()
print(f"`F777No account yet?`f  `[Register`{m.page_path}/register.mu]")
print(m.nav_bar(None))
m.print_footer()
