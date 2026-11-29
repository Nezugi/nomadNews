#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.require_admin(token)

back = f"{m.page_path}/admin/admin.mu`session={token}"
print(f">{m.mu(m.site_name)} — Categories")
print(m.nav_bar(user, token, back_url=back))

COLORS = [
    ("Red", "f55"), ("Orange", "ca4"), ("Yellow", "fd4"), ("Green", "1a6"),
    ("Teal", "4be"), ("Blue", "4af"), ("Purple", "a4f"), ("Pink", "f4a"),
    ("Brown", "a64"), ("Gray", "777"),
]
COLOR_MAP = {name: hexv for name, hexv in COLORS}

action = os.environ.get("var_action", "")
cid_s  = os.environ.get("var_cid", "")
cid    = int(cid_s) if cid_s.isdigit() else None
existing = m.get_category(cid) if cid else None

def edit_link(extra=""):
    base = f"{m.page_path}/admin/categories.mu`"
    parts = []
    if cid:
        parts.append(f"cid={cid}")
    if extra:
        parts.append(extra)
    parts.append(f"session={token}")
    return base + "|".join(parts)

# Both come from link parameters and are stored / spliced into Micron
# commands (`F<color>), so only known-good values are accepted.
color = m.safe_color(os.environ.get("var_color", "").strip() or (existing["color"] if existing else "777"))
vis   = os.environ.get("var_vis", "").strip() or (existing["visibility"] if existing else "public")
if vis not in ("public", "restricted"):
    vis = "public"
picking_color = action == "pick_color"
picking_vis   = action == "pick_vis"

# ── Delete ────────────────────────────────────────────────────────────────
if action == "delete" and cid:
    target_s = os.environ.get("var_target", "")
    target = int(target_s) if target_s.isdigit() else None
    ok, msg = m.delete_category(cid, target)
    (m.success if ok else m.error)(msg)
    if ok:
        cid, existing = None, None

# ── Toggle group membership for a restricted category ───────────────────────
if action == "toggle_group" and cid:
    gid = m.safe_int(os.environ.get("var_gid", "0"))
    current = {g["id"] for g in m.get_category_groups(cid)}
    m.set_category_in_group(cid, gid, gid not in current)
    m.success("Group access updated.")

# ── Save (create or update) ──────────────────────────────────────────────────
if action == "save":
    try:
        name = m.form_text(os.environ.get("field_name", "")).strip()[:40]
        desc = m.form_text(os.environ.get("field_description", "")).strip()[:200]
        icon = m.form_text(os.environ.get("field_icon", "")).strip()[:2] or "*"
        slug = os.environ.get("field_slug", "").strip().lower()[:30]
        if not name:
            raise ValueError("Name is required.")
        if cid:
            m.update_category(cid, name, desc, icon, color, vis)
            m.success("Category updated.")
        else:
            if not slug:
                raise ValueError("Slug is required for a new category.")
            if m.get_category_by_slug(slug):
                raise ValueError("Slug already in use.")
            m.create_category(slug, name, desc, icon, color, vis)
            m.success("Category created.")
            cid = None
    except ValueError as e:
        m.error(str(e))
    except Exception as e:
        m.error(f"Error: {e}")

print()

# ── Color picker step ────────────────────────────────────────────────────────
if picking_color:
    print(">>Pick a Color")
    for name, hexv in COLORS:
        print(f"`F{hexv}[{name}]`f  `[choose`{edit_link(f'color={hexv}')}]")
    print()
    m.print_footer()
    sys.exit()

# ── Visibility picker step ───────────────────────────────────────────────────
if picking_vis:
    print(">>Pick Visibility")
    print(f"`[Public (everyone can see)`{edit_link(f'color={color}|vis=public')}]")
    print(f"`[Restricted (only selected groups)`{edit_link(f'color={color}|vis=restricted')}]")
    print()
    m.print_footer()
    sys.exit()

# ── Delete confirmation step ─────────────────────────────────────────────────
if action == "delete_confirm" and existing:
    print(f">>Delete '{m.mu(existing['name'])}'?")
    article_count = m.count_all_articles_in_category(cid)
    if article_count:
        print(f"`F777This category has {article_count} article(s) — pick where to move them, "
              "then it will be deleted:`f")
        print()
        for other in m.get_categories():
            if other["id"] == cid:
                continue
            print(f"{m.category_badge(other)}  "
                  f"`[Move articles here & Delete`{m.page_path}/admin/categories.mu`cid={cid}|action=delete|target={other['id']}|session={token}]")
    else:
        print("`F777This category has no articles.`f")
        print(f"`[Confirm Delete`{m.page_path}/admin/categories.mu`cid={cid}|action=delete|session={token}]")
    print()
    print(f"`[Cancel`{m.page_path}/admin/categories.mu`session={token}]")
    print()
    m.print_footer()
    sys.exit()

# ── Category list ─────────────────────────────────────────────────────────────
print(">>Categories")
all_cats = m.get_categories()
for c in all_cats:
    badge = m.category_badge(c)
    vis_tag = "`F777(public)`f" if c["visibility"] == "public" else "`Ff55(restricted)`f"
    print(f"{badge} {vis_tag}  `[Edit`{m.page_path}/admin/categories.mu`cid={c['id']}|session={token}]", end="")
    if len(all_cats) > 1:
        print(f"  `Ff55`[Delete`{m.page_path}/admin/categories.mu`cid={c['id']}|action=delete_confirm|session={token}]`f", end="")
    print()

print()
print(">>New Category")

# ── Create/Edit form ──────────────────────────────────────────────────────────
if existing:
    print(f">>>Editing: {m.mu(existing['name'])}")
else:
    print(">>>New Category")
    print("Slug (URL-safe identifier, cannot be changed later):")
    print("`B333`<30|slug`>`b")

print("Name:")
print(f"`B333`<40|name`{m.mu_field(existing['name']) if existing else ''}>`b")
print("Description:")
print(f"`B333`<50|description`{m.mu_field(existing['description']) if existing else ''}>`b")
print("Icon (1-2 characters):")
print(f"`B333`<2|icon`{m.mu_field(existing['icon']) if existing else '*'}>`b")

print(f"Color: `F{color}[preview]`f  `[change`{edit_link('action=pick_color')}]")
vis_label = "Public" if vis == "public" else "Restricted"
print(f"Visibility: `!{vis_label}`!  `[change`{edit_link('action=pick_vis')}]")

if existing and vis == "restricted":
    print()
    print(">>>Allowed Groups")
    allowed_ids = {g["id"] for g in m.get_category_groups(cid)}
    for g in m.get_groups():
        gid = g["id"]
        mark = "`F1a6[x]`f" if gid in allowed_ids else "`F777[ ]`f"
        toggle = "Remove" if gid in allowed_ids else "Add"
        print(f"{mark} {m.mu(g['name'])}  `[{toggle}`{edit_link(f'action=toggle_group|gid={gid}|color={color}|vis={vis}')}]")
    if not m.get_groups():
        print("`F777No groups exist yet.`f  "
              f"`[Create one`{m.page_path}/admin/groups.mu`session={token}]")

print()
if cid:
    print(f"`[Save`{m.page_path}/admin/categories.mu`*|cid={cid}|action=save|color={color}|vis={vis}|session={token}]")
else:
    print(f"`[Create`{m.page_path}/admin/categories.mu`*|action=save|color={color}|vis={vis}|session={token}]")
print()

m.print_footer()
