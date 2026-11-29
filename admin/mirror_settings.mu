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
print(f">{m.mu(m.site_name)} — Mirror Settings")
print(m.nav_bar(user, token, back_url=back))

# ─── Origin role: let other sites mirror this one ──────────────────────────
if action == "save_export_pw":
    pw = os.environ.get("field_mirror_export_pw", "")
    if len(pw) < 6:
        m.error("Export password must be at least 6 characters.")
    else:
        m.set_mirror_export_password(pw)
        m.success("Export password set. Still disabled below until you turn it on.")

if action == "toggle_export_enabled":
    if not m.mirror_export_is_enabled() and not m.mirror_export_password_is_set():
        m.error("Set an export password before enabling this.")
    else:
        m.set_mirror_export_enabled(not m.mirror_export_is_enabled())
        m.success("Mirror export enabled." if m.mirror_export_is_enabled() else "Mirror export disabled.")

# ─── Mirror role: this site mirrors another one ─────────────────────────────
if action == "save_mirror_config":
    origin_addr = os.environ.get("field_mirror_origin_address", "").strip()
    origin_pw   = os.environ.get("field_mirror_origin_pw", "")
    interval    = m.safe_int(os.environ.get("field_mirror_interval", ""), m.MIRROR_SYNC_INTERVAL_DEFAULT_MINUTES)
    if not origin_addr or len(origin_addr) < 20:
        m.error("Enter the origin site's LXMF bot address (shown on its own lxmf_bot.py startup, or its admin panel).")
    elif not origin_pw:
        m.error("Enter the origin's mirror export password.")
    elif interval < m.MIRROR_SYNC_INTERVAL_FLOOR_MINUTES:
        m.error(f"Sync interval must be at least {m.MIRROR_SYNC_INTERVAL_FLOOR_MINUTES} minutes.")
    else:
        m.set_mirror_config(origin_addr, origin_pw, interval)
        m.success("Mirror configuration saved. Still disabled below until you turn it on.")

if action == "mirror_enable":
    if not (m.get_setting(m.MIRROR_ORIGIN_ADDRESS_KEY, "") and m.get_setting(m.MIRROR_ORIGIN_PW_KEY, "")):
        m.error("Save the origin address and password before enabling mirror mode.")
    else:
        m.set_mirror_enabled(True)
        m.success("Mirror mode enabled. Syncing starts on the next cycle (requires lxmf_bot.py to be running).")

if action == "mirror_disable_keep":
    m.mirror_disable_and_keep()
    m.success("Mirror mode disabled. Existing mirrored content was kept — the site is normal/editable again.")

if action == "mirror_disable_reset":
    m.mirror_disable_and_reset()
    m.success("Mirror mode disabled and all mirrored content was reset — default categories reseeded.")

print()
print("`F777A node can let other sites mirror it, mirror another site itself,")
print("or both at once — the two roles below are independent.`f")

# ─── Origin status/config ───────────────────────────────────────────────────
print()
print(">>Let Other Sites Mirror This One")
if m.mirror_export_is_enabled():
    print("`F1a6ENABLED`f — MIRROR_EXPORT requests with the right password get a full public-content export.")
    print(f"`[Disable`{m.page_path}/admin/mirror_settings.mu`action=toggle_export_enabled|session={token}]")
elif m.mirror_export_password_is_set():
    print("`F777Password set, but disabled.`f")
    print(f"`[Enable`{m.page_path}/admin/mirror_settings.mu`action=toggle_export_enabled|session={token}]")
else:
    print("`F777Not configured — set a password below first.`f")
print()
print("`F777Only public categories and published articles are ever exported —")
print("restricted (group-gated) categories never leave this site, since a")
print("mirror has no logins/groups to protect them with.`f")
print("Export password (never shown once set):")
print("`B333`<!24|mirror_export_pw`>`b")
print(f"`[Save Password`{m.page_path}/admin/mirror_settings.mu`*|action=save_export_pw|session={token}]")

# ─── Mirror status/config ───────────────────────────────────────────────────
print()
print(">>This Site Is a Mirror Of")
if m.mirror_is_enabled():
    origin_name  = m.get_setting(m.MIRROR_ORIGIN_SITE_NAME_KEY, "") or "(unknown until first sync)"
    last_sync    = m.get_setting(m.MIRROR_LAST_SYNC_AT_KEY, "")
    last_attempt = m.get_setting(m.MIRROR_LAST_ATTEMPT_AT_KEY, "")
    print(f"`Ff55ACTIVE`f — mirroring {m.mu(origin_name)}")
    print(f"`F777Last successful sync: {m.fmt_time(last_sync) if last_sync else 'never yet'}`f")
    print(f"`F777Last sync attempt:    {m.fmt_time(last_attempt) if last_attempt else 'never yet'}`f")
    print()
    print("`F777Disabling: keep the last mirrored content as normal site content")
    print("going forward, or reset back to an empty, freshly-seeded site.`f")
    print(f"`[Disable & Keep Content`{m.page_path}/admin/mirror_settings.mu`action=mirror_disable_keep|session={token}]")
    print(f"`[Disable & Reset (start empty)`{m.page_path}/admin/mirror_settings.mu`action=mirror_disable_reset|session={token}]")
else:
    print("`F777Not active.`f")
    print(f"`[Enable`{m.page_path}/admin/mirror_settings.mu`action=mirror_enable|session={token}]")

print()
print("`F777While active: login/registration/comments/submissions are disabled")
print("for regular visitors — only an existing admin account can still log in,")
print("to manage these settings. A background thread in lxmf_bot.py pulls")
print("fresh content from the origin on the interval below (requires")
print("lxmf_bot.py to actually be running).`f")
print()
print("Origin's LXMF bot address:")
print(f"`B333`<40|mirror_origin_address`{m.mu_field(m.get_setting(m.MIRROR_ORIGIN_ADDRESS_KEY, ''))}>`b")
print("Origin's mirror export password:")
print("`B333`<!24|mirror_origin_pw`>`b")
print("Sync interval (minutes):")
interval_current = m.get_setting(m.MIRROR_SYNC_INTERVAL_KEY, "") or str(m.MIRROR_SYNC_INTERVAL_DEFAULT_MINUTES)
print(f"`B333`<6|mirror_interval`{interval_current}>`b")
print(f"`[Save Configuration`{m.page_path}/admin/mirror_settings.mu`*|action=save_mirror_config|session={token}]")

m.print_footer()
