#!/usr/bin/env python3
# CLI: Create an admin account, or link an identity to and promote an
# existing account to admin. Identity-only — this app has no password
# login, so there is no password to set here either.

import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as m

username = input("Username: ").strip()
if not username:
    print("Error: Username must not be empty.")
    sys.exit(1)

print(
    "Node identity hash (32 hex characters) — this is the operator's own\n"
    "NomadNet identity. Enable 'Identify to Nodes' in NomadNet settings,\n"
    "browse to this site's register.mu page once, and it will show the\n"
    "detected hash to copy from."
)
identity_hash = input("Identity hash: ").strip().lower()
if not m.is_valid_identity(identity_hash):
    print("Error: Not a valid 32-character hex identity hash.")
    sys.exit(1)

existing = m.get_user_by_name(username)
if existing:
    ok, msg = m.admin_set_identity(existing["id"], identity_hash)
    if not ok:
        print(f"Error: {msg}")
        sys.exit(1)
    con = m.get_db()
    con.execute("UPDATE users SET is_admin=1 WHERE id=?", (existing["id"],))
    con.commit()
    con.close()
    print(f"User '{username}' linked to this identity and promoted to admin.")
else:
    uid, err = m.register_user_identity(username, identity_hash)
    if err:
        print(f"Error: {err}")
        sys.exit(1)
    con = m.get_db()
    con.execute("UPDATE users SET is_admin=1 WHERE id=?", (uid,))
    con.commit()
    con.close()
    print(f"Admin account '{username}' created and linked to this identity.")
