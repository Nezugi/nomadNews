#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main as m

print("#!c=0")
token  = os.environ.get("var_session", "")
user   = m.require_backup_access(token)
action = os.environ.get("var_action", "")
is_admin = bool(user["is_admin"])

back = f"{m.page_path}/admin/admin.mu`session={token}"
print(f">{m.site_name} — Backup & Restore")
print(m.nav_bar(user, token, back_url=back))

if action == "export":
    filename = m.export_backup()
    m.success(f"Backup created: {filename}")

if action == "import" and is_admin:
    filename = os.environ.get("var_file", "")
    ok, message = m.import_backup(filename)
    if ok:
        m.success(message)
    else:
        m.error(message)

if action == "delete" and is_admin:
    filename = os.environ.get("var_file", "")
    m.delete_backup_file(filename)
    m.success("Backup file deleted.")

print()
print(">>Export")
print("`F777Creates a snapshot of all articles, users, categories, comments,")
print("permissions and settings (passwords are never included) as a")
print("downloadable file.`f")
print()
print(f"`[Create Backup Now`{m.page_path}/admin/backup.mu`action=export|session={token}]")

if is_admin:
    print()
    print(">>Import")
    print("`Ff55Warning: importing REPLACES all current articles, users, comments")
    print("and settings with the contents of the chosen file. This cannot be undone")
    print("except by importing an older backup.`f")
    print("`F777There is no file upload in this system — place the backup file into")
    print(f"`F777{m.files_path} yourself (e.g. by re-using a previous export, or")
    print("copying one in via shell access) before importing it here.`f")

print()
print(">>Backup Files")
files = m.list_backup_files()
if not files:
    print("`F777No backup files yet.`f")
for fname in files:
    print(f"`!{fname}`!")
    if is_admin:
        print(f"`[Download`{m.file_path}/{fname}]  "
              f"`[Import This`{m.page_path}/admin/backup.mu`*|action=import|file={fname}|session={token}]  "
              f"`[Delete`{m.page_path}/admin/backup.mu`action=delete|file={fname}|session={token}]")
    else:
        print(f"`[Download`{m.file_path}/{fname}]")
    print()

print()
bot_address = m.get_setting("lxmf_bot_address", "")
if bot_address:
    print(f"`F777Prefer to grab a backup over LXMF? Send \"BACKUP\" to:`f {m.lxmf_link(bot_address)}")
else:
    print("`F777Prefer to grab a backup over LXMF? Send \"BACKUP\" to the submission")
    print("address (see LXMF Submissions in the admin menu).`f")

m.print_footer()
