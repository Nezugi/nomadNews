#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main as m

print("#!c=0")
token   = os.environ.get("var_session", "")
user    = m.require_admin(token)
action  = os.environ.get("var_action", "")
uid_str = os.environ.get("var_uid", "")

back = f"{m.page_path}/admin/admin.mu`session={token}"
print(f">{m.mu(m.site_name)} — Editor Permissions")
print(m.nav_bar(user, token, back_url=back))

# (link key, DB column, display label)
CAT_FIELDS = [
    ("write",    "can_write",             "Write articles"),
    ("publish",  "can_publish",           "Publish (own & others' pending)"),
    ("editown",  "can_edit_own",          "Edit own articles"),
    ("editoth",  "can_edit_others",       "Edit others' articles"),
    ("delete",   "can_delete",            "Delete articles"),
    ("breaking", "can_breaking_news",     "Mark as Breaking News"),
    ("approve",  "can_approve_editors",   "Approve editor applications"),
    ("moderate", "can_moderate_comments", "Moderate comments"),
]

USER_FIELDS = [
    ("comment", "can_comment",        "Write comments"),
    ("vote",    "can_vote",           "Vote on comments"),
    ("submit",  "can_submit_article", "Submit articles for review"),
    ("list",    "can_create_list",    "Create reading lists"),
    ("about",   "can_edit_about",     "Edit the About page"),
    ("backup",  "can_manage_backup",  "Create & download backups"),
]

# ── Toggle a single category right ────────────────────────────────────────────
if action == "toggle_cat" and uid_str:
    try:
        uid   = int(uid_str)
        cid   = int(os.environ.get("var_cid", "0"))
        field = os.environ.get("var_field", "")
        col_map = {key: col for key, col, _ in CAT_FIELDS}
        if field not in col_map:
            raise ValueError("Unknown field.")
        cp = m.get_cat_perm(uid, cid)
        current = {col: (cp[col] if cp else 0) for _, col, _ in CAT_FIELDS}
        current[col_map[field]] = 0 if current[col_map[field]] else 1
        m.set_cat_perm(uid, cid, current["can_write"], current["can_publish"],
                        current["can_edit_own"], current["can_edit_others"],
                        current["can_delete"], current["can_breaking_news"],
                        current["can_approve_editors"], current["can_moderate_comments"])
        m.success("Category permissions updated.")
    except Exception as e:
        m.error(f"Error: {e}")

# ── Toggle a single user-level right ──────────────────────────────────────────
if action == "toggle_user" and uid_str:
    try:
        uid   = int(uid_str)
        field = os.environ.get("var_field", "")
        col_map = {key: col for key, col, _ in USER_FIELDS}
        if field not in col_map:
            raise ValueError("Unknown field.")
        up = m.get_user_permissions(uid)
        current = {col: (up[col] if up else 0) for _, col, _ in USER_FIELDS}
        current[col_map[field]] = 0 if current[col_map[field]] else 1
        m.set_user_permissions(uid, current["can_comment"], current["can_vote"],
                                current["can_submit_article"], current["can_create_list"],
                                current["can_edit_about"], current["can_manage_backup"])
        m.success("User permissions updated.")
    except Exception as e:
        m.error(f"Error: {e}")

# ── Set editor title ───────────────────────────────────────────────────────────
if action == "set_title" and uid_str:
    try:
        uid = int(uid_str)
        title = m.form_text(os.environ.get("field_editor_title", "")).strip()[:40]
        con = m.get_db()
        con.execute("UPDATE users SET editor_title=? WHERE id=?", (m.escape_micron(title), uid))
        con.commit()
        con.close()
        m.success("Editor title updated.")
    except Exception as e:
        m.error(f"Error: {e}")

# ── Link/clear a user's node identity ────────────────────────────────────────
# Recovery path: this site has no password login, so an account with no
# linked identity has no way back in on its own — and can't just
# re-register under the same username either, since it's already taken.
if action == "set_identity" and uid_str:
    try:
        uid = int(uid_str)
        identity_hash = os.environ.get("field_identity_hash", "")
        ok, msg = m.admin_set_identity(uid, identity_hash)
        (m.success if ok else m.error)(msg)
    except Exception as e:
        m.error(f"Error: {e}")

if action == "clear_identity" and uid_str:
    try:
        uid = int(uid_str)
        m.admin_clear_identity(uid)
        m.success("Identity unlinked.")
    except Exception as e:
        m.error(f"Error: {e}")

# ── Select user ────────────────────────────────────────────────────────────────
sel_user = None
if uid_str:
    try:
        sel_user = m.get_user_by_id(int(uid_str))
    except Exception:
        sel_user = None

con   = m.get_db()
users = con.execute("SELECT * FROM users ORDER BY username").fetchall()
con.close()

print()
print(">>User List")
for u in users:
    badge = "`F1a6 Admin`f" if u["is_admin"] else "`F777 User`f"
    title_tag = f"  `F4af({m.mu(u['editor_title'])})`f" if u["editor_title"] else ""
    print(f"{badge}  `[{m.mu_label(u['username'])}`{m.page_path}/admin/permissions.mu`uid={u['id']}|session={token}]{title_tag}")

if sel_user:
    print()
    print(f">>Permissions: {m.mu(sel_user['username'])}")

    if sel_user["is_admin"]:
        print()
        print("`F1a6This user is an admin and already has every right in every category.`f")

    print()
    print(">>>Editor Title")
    print(f"`F777Current:`f {m.mu(sel_user['editor_title']) or '(none)'}")
    print(f"`B333`<40|editor_title`{m.mu_field(sel_user['editor_title'])}>`b")
    print(f"`[Set Title`{m.page_path}/admin/permissions.mu`*|action=set_title|uid={sel_user['id']}|session={token}]")

    print()
    print(">>>Node Identity")
    print(f"`F777Current:`f {m.mu(sel_user['identity_hash']) or '(none linked — this account cannot log in)'}")
    print("`F777There is no password login on this site — linking an identity here")
    print("is the only way back in for an account that lost or never had one")
    print("(e.g. it can't just re-register, the username is already taken).`f")
    print("`B333`<32|identity_hash`>`b")
    print(f"`[Link`{m.page_path}/admin/permissions.mu`*|action=set_identity|uid={sel_user['id']}|session={token}]", end="")
    if sel_user["identity_hash"]:
        print(f"  `Ff55`[Clear`{m.page_path}/admin/permissions.mu`action=clear_identity|uid={sel_user['id']}|session={token}]`f", end="")
    print()

    print()
    print(">>>User Rights (not editorial)")
    up = m.get_user_permissions(sel_user["id"])
    for key, col, label in USER_FIELDS:
        granted = bool(up and up[col])
        mark = "`F1a6[x]`f" if granted else "`F777[ ]`f"
        toggle_label = "Revoke" if granted else "Grant"
        print(f"{mark} {label}  "
              f"`[{toggle_label}`{m.page_path}/admin/permissions.mu`action=toggle_user|field={key}|uid={sel_user['id']}|session={token}]")

    print()
    print(">>>Category Rights")
    for cat in m.get_categories():
        cp = m.get_cat_perm(sel_user["id"], cat["id"])
        print()
        print(m.category_badge(cat))
        cid = cat["id"]
        for key, col, label in CAT_FIELDS:
            granted = bool(cp and cp[col])
            mark = "`F1a6[x]`f" if granted else "`F777[ ]`f"
            toggle_label = "Revoke" if granted else "Grant"
            print(f"{mark} {label}  "
                  f"`[{toggle_label}`{m.page_path}/admin/permissions.mu`action=toggle_cat|field={key}|cid={cid}|uid={sel_user['id']}|session={token}]")

m.print_footer()
