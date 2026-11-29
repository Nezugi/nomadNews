#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.require_admin(token)

back = f"{m.page_path}/admin/admin.mu`session={token}"
print(f">{m.mu(m.site_name)} — Groups")
print(m.nav_bar(user, token, back_url=back))

action = os.environ.get("var_action", "")
gid_s  = os.environ.get("var_gid", "")
gid    = int(gid_s) if gid_s.isdigit() else None

if action == "create":
    name = m.form_text(os.environ.get("field_name", "")).strip()[:40]
    desc = m.form_text(os.environ.get("field_description", "")).strip()[:150]
    if not name:
        m.error("Name is required.")
    else:
        m.create_group(name, desc)
        m.success("Group created.")

if action == "toggle_member" and gid:
    uid = m.safe_int(os.environ.get("var_uid", "0"))
    con = m.get_db()
    is_member = con.execute(
        "SELECT 1 FROM user_groups WHERE user_id=? AND group_id=?", (uid, gid)
    ).fetchone() is not None
    con.close()
    m.set_user_in_group(uid, gid, not is_member)
    m.success("Membership updated.")

print()
print(">>Groups")
for g in m.get_groups():
    print(f"`!{m.mu(g['name'])}`!  `[Manage`{m.page_path}/admin/groups.mu`gid={g['id']}|session={token}]")

if not m.get_groups():
    print("`F777No groups yet.`f")

print()
print(">>New Group")
print("Name:")
print("`B333`<40|name`>`b")
print("Description:")
print("`B333`<50|description`>`b")
print(f"`[Create`{m.page_path}/admin/groups.mu`*|action=create|session={token}]")

if gid:
    group = m.get_group(gid)
    if group:
        print()
        print(f">>Members: {m.mu(group['name'])}")
        con = m.get_db()
        users = con.execute("SELECT * FROM users ORDER BY username").fetchall()
        member_ids = {u["id"] for u in con.execute(
            "SELECT u.id FROM users u JOIN user_groups ug ON ug.user_id=u.id WHERE ug.group_id=?", (gid,)
        ).fetchall()}
        con.close()
        for u in users:
            uid = u["id"]
            mark = "`F1a6[x]`f" if uid in member_ids else "`F777[ ]`f"
            toggle = "Remove" if uid in member_ids else "Add"
            print(f"{mark} {m.mu(u['username'])}  `[{toggle}`{m.page_path}/admin/groups.mu`gid={gid}|action=toggle_member|uid={uid}|session={token}]")

print()
m.print_footer()
