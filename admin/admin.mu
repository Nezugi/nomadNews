#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.require_admin(token)

print(f">{m.mu(m.site_name)} — Admin")
print(m.nav_bar(user, token, back_url=f"{m.page_path}/index.mu`session={token}"))

con = m.get_db()
total_users     = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
total_articles  = con.execute("SELECT COUNT(*) FROM articles WHERE status='published'").fetchone()[0]
pending_count   = con.execute("SELECT COUNT(*) FROM articles WHERE status='pending'").fetchone()[0]
pending_apps    = con.execute("SELECT COUNT(*) FROM editor_applications WHERE status='pending'").fetchone()[0]
con.close()

print()
print(">>Overview")
print(f"`F777Users:              `f{total_users}")
print(f"`F777Published Articles: `f{total_articles}")
print(f"`F777Pending Review:     `f{pending_count}")
print(f"`F777Pending Applications:`f {pending_apps}")

print()
print(">>Management")
print(f"`[Site Settings`{m.page_path}/admin/site_settings.mu`session={token}]")
print(f"`[Categories`{m.page_path}/admin/categories.mu`session={token}]")
print(f"`[Groups`{m.page_path}/admin/groups.mu`session={token}]")
print(f"`[Editor Permissions`{m.page_path}/admin/permissions.mu`session={token}]")
print(f"`[Default New-User Rights`{m.page_path}/admin/default_permissions.mu`session={token}]")
print(f"`[Breaking News`{m.page_path}/admin/breaking_news.mu`session={token}]")
print(f"`[Rejected Archive`{m.page_path}/admin/rejected_archive.mu`session={token}]")
print(f"`[Withdrawn Archive`{m.page_path}/admin/withdrawn_archive.mu`session={token}]")
print(f"`[Backup & Restore`{m.page_path}/admin/backup.mu`session={token}]")
print(f"`[Site Protection Limits`{m.page_path}/admin/limits.mu`session={token}]")
print(f"`[LXMF Submissions`{m.page_path}/admin/lxmf_submissions.mu`session={token}]")
print(f"`[Mirror Settings`{m.page_path}/admin/mirror_settings.mu`session={token}]")
print(f"`[Category Subscriptions`{m.page_path}/admin/subscriptions.mu`session={token}]")
print(f"`Ff55`[Emergency Wipe`{m.page_path}/admin/wipe_settings.mu`session={token}]`f")
m.print_footer()
