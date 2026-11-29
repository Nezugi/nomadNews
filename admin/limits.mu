#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main as m

print("#!c=0")
token  = os.environ.get("var_session", "")
user   = m.require_admin(token)
action = os.environ.get("var_action", "")

back = f"{m.page_path}/admin/admin.mu`session={token}"
print(f">{m.mu(m.site_name)} — Site Protection Limits")
print(m.nav_bar(user, token, back_url=back))

# (settings key, field name, label, unit hint)
GROUPS = [
    ("Comments", [
        ("rl_comment_count",  "rl_comment_count",  "Max comments per user, per window", ""),
        ("rl_comment_window", "rl_comment_window", "Window length", "seconds"),
        ("max_total_comments", "max_total_comments", "Max total comments sitewide (hard cap)", ""),
    ]),
    ("Votes", [
        ("rl_vote_count",  "rl_vote_count",  "Max votes per user, per window", ""),
        ("rl_vote_window", "rl_vote_window", "Window length", "seconds"),
        ("max_total_votes", "max_total_votes", "Max total votes sitewide (hard cap)", ""),
    ]),
    ("Articles", [
        ("rl_article_count",  "rl_article_count",  "Max articles per user, per window", ""),
        ("rl_article_window", "rl_article_window", "Window length", "seconds"),
    ]),
    ("LXMF Submissions (unmatched senders)", [
        ("rl_lxmf_sender_count",  "rl_lxmf_sender_count",  "Max submissions per sender, per window", ""),
        ("rl_lxmf_sender_window", "rl_lxmf_sender_window", "Per-sender window length", "seconds"),
        ("rl_lxmf_global_count",  "rl_lxmf_global_count",  "Max submissions sitewide, per window", ""),
        ("rl_lxmf_global_window", "rl_lxmf_global_window", "Sitewide window length", "seconds"),
    ]),
    ("LXMF Backup Requests", [
        ("rl_lxmf_backup_count",  "rl_lxmf_backup_count",  "Max backup requests per user, per window", ""),
        ("rl_lxmf_backup_window", "rl_lxmf_backup_window", "Window length", "seconds"),
    ]),
    ("Emergency Wipe Attempts (per sender, never sitewide)", [
        ("rl_wipe_attempt_count",  "rl_wipe_attempt_count",  "Max WIPE attempts per sender, per window", ""),
        ("rl_wipe_attempt_window", "rl_wipe_attempt_window", "Window length", "seconds"),
    ]),
    ("Mirror Export Requests (per sender)", [
        ("rl_mirror_export_count",  "rl_mirror_export_count",  "Max MIRROR_EXPORT requests per sender, per window", ""),
        ("rl_mirror_export_window", "rl_mirror_export_window", "Window length", "seconds"),
    ]),
    ("Wrong LXMF Passwords (publish password, mirror export password)", [
        ("rl_pw_fail_sender_count",  "rl_pw_fail_sender_count",  "Max wrong passwords per sender, per window", ""),
        ("rl_pw_fail_sender_window", "rl_pw_fail_sender_window", "Per-sender window length", "seconds"),
        ("rl_pw_fail_global_count",  "rl_pw_fail_global_count",  "Max wrong passwords sitewide, per window", ""),
        ("rl_pw_fail_global_window", "rl_pw_fail_global_window", "Sitewide window length", "seconds"),
    ]),
    ("Category Subscriptions", [
        ("rl_subscribe_count",      "rl_subscribe_count",      "Max SUBSCRIBE/UNSUBSCRIBE per sender, per window", ""),
        ("rl_subscribe_window",     "rl_subscribe_window",     "Window length", "seconds"),
        ("max_total_subscriptions", "max_total_subscriptions", "Max total subscriptions sitewide (hard cap)", ""),
    ]),
    ("LATEST Requests (per sender)", [
        ("rl_latest_count",  "rl_latest_count",  "Max LATEST requests per sender, per window", ""),
        ("rl_latest_window", "rl_latest_window", "Window length", "seconds"),
    ]),
    ("Registration", [
        ("rl_register_global_count",    "rl_register_global_count",    "Max registrations sitewide, per window", ""),
        ("rl_register_global_window",   "rl_register_global_window",   "Sitewide window length", "seconds"),
        ("rl_register_identity_count",  "rl_register_identity_count",  "Max registrations per identity, per window", ""),
        ("rl_register_identity_window", "rl_register_identity_window", "Per-identity window length", "seconds"),
        ("max_total_users", "max_total_users", "Max total registered users (hard cap)", ""),
    ]),
    ("Article Views", [
        ("rl_view_count",  "rl_view_count",  "Max views counted per viewer, per window", ""),
        ("rl_view_window", "rl_view_window", "Per-viewer window length", "seconds"),
        ("rl_sitewide_views_per_min", "rl_sitewide_views_per_min",
         "Max article view requests per minute, sitewide (main load guard)", ""),
    ]),
    ("LXMF Address Linking (VERIFY codes)", [
        ("rl_lxmf_verify_count",         "rl_lxmf_verify_count",         "Max attempts per sender, per window", ""),
        ("rl_lxmf_verify_window",        "rl_lxmf_verify_window",        "Per-sender window length", "seconds"),
        ("rl_lxmf_verify_global_count",  "rl_lxmf_verify_global_count",  "Max attempts sitewide, per window", ""),
        ("rl_lxmf_verify_global_window", "rl_lxmf_verify_global_window", "Sitewide window length", "seconds"),
    ]),
]

ALL_KEYS = [key for _, fields in GROUPS for key, _, _, _ in fields]

if action == "save":
    errors = []
    for key in ALL_KEYS:
        raw = os.environ.get(f"field_{key}", "").strip()
        if not raw.isdigit() or int(raw) < 1:
            errors.append(key)
            continue
        m.set_setting(key, raw)
    if errors:
        m.error(f"Ignored invalid (must be a positive whole number): {', '.join(errors)}")
    else:
        m.success("Limits saved.")

if action == "reset":
    for key in ALL_KEYS:
        m.set_setting(key, str(m.LIMIT_DEFAULTS[key]))
    m.success("All limits reset to their Raspberry-Pi-4-sized defaults.")

print()
print("`F777These protect the node from being overloaded or flooded — comment/")
print("vote/article rate limits are per user, registration and article-view")
print("limits also have sitewide caps. Defaults are sized for comfortable,")
print("sustained headroom on a Raspberry Pi 4; raise them if your hardware")
print("can take more, lower them if the node struggles under load.`f")
print()

con = m.get_db()
current_totals = {
    "comments": con.execute("SELECT COUNT(*) FROM comments").fetchone()[0],
    "votes":    con.execute("SELECT COUNT(*) FROM comment_votes").fetchone()[0],
    "users":    con.execute("SELECT COUNT(*) FROM users").fetchone()[0],
}
con.close()
print(f"`F777Current totals — comments: {current_totals['comments']}, "
      f"votes: {current_totals['votes']}, users: {current_totals['users']}`f")
print()

for group_name, fields in GROUPS:
    print(f">>{group_name}")
    for key, field_name, label, unit in fields:
        current = m.get_limit(key)
        unit_s = f" ({unit})" if unit else ""
        print(f"{label}{unit_s}:")
        print(f"`B333`<10|{field_name}`{current}>`b")
    print()

print(f"`[Save`{m.page_path}/admin/limits.mu`*|action=save|session={token}]  "
      f"`[Reset to Defaults`{m.page_path}/admin/limits.mu`action=reset|session={token}]")

m.print_footer()
