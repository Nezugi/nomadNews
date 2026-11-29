#!/usr/bin/env python3
"""Hostile-content rendering test against the REAL NomadNet Micron parser.

Every user-influenced text field is filled — directly in the DB, i.e.
bypassing any escaping done when content is saved (legacy rows, mirror
and backup imports, LXMF) — with a payload that contains each Micron
hazard, tagged with a unique marker. Every page is then rendered for every
role and parsed exactly like NomadNet's browser would. Invariants:

  * no link may point anywhere the payload chose ("evil"),
  * no session token may become visible as plain text,
  * nothing may vanish or change meaning: a line starting with # (comment),
    - (divider), > (heading) or < (depth reset), a backslash, Micron
    formatting codes, a ] inside a link label — all must reach the reader
    as the literal characters,
  * a prefilled form field must contain the complete value (> used to end
    it early; a newline used to break the field altogether).

Run: python3 tests/test_micron_escaping.py          (unittest)
     python3 tests/test_micron_escaping.py --report (list every violation)
"""
import glob
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness       # noqa: E402
import seed          # noqa: E402
import smoke_pages   # noqa: E402
from micron_render import HAVE_PARSER, render  # noqa: E402


def inline(tag):
    # ]..[ for link labels, > for form fields, raw Micron formatting and a
    # raw Micron link, a backslash
    return f"]{tag}A[ x>y `Ff00{tag}RED`f `[EVIL`:/page/evil.mu] C:\\{tag}BS"


def multi(tag):
    return (inline(tag) + f"\n#{tag}HID\n-{tag}DASH\n>{tag}HEAD\n<{tag}LT\n\\{tag}LEAD")


# field → marker; markers are Q + two digits so they can't collide with the
# fixed suffixes (A, RED, BS, HID, DASH, HEAD, LT, LEAD)
FIELDS = {}


def tag_for(name):
    if name not in FIELDS:
        FIELDS[name] = f"Q{len(FIELDS) + 10:02d}"
    return FIELDS[name]


def seed_hostile(m, s):
    con = m.get_db()
    ex = con.execute

    def art(aid, **cols):
        for col, val in cols.items():
            ex(f"UPDATE articles SET {col}=? WHERE id=?", (val, aid))

    art(s["a_pub"], title=inline(tag_for("article.title")), teaser=inline(tag_for("article.teaser")),
        body=multi(tag_for("article.body")), sources=multi(tag_for("article.sources")),
        breaking_headline=inline(tag_for("article.breaking_headline")))
    art(s["a_other"], author_name=inline(tag_for("article.author_name")))
    art(s["a_pending"], title=inline(tag_for("pending.title")), body=multi(tag_for("pending.body")))
    art(s["a_rejected"], rejection_reason=inline(tag_for("article.rejection_reason")))
    art(s["a_withdrawn"], withdrawn_reason=inline(tag_for("article.withdrawn_reason")))
    ex("UPDATE categories SET name=?, description=? WHERE id=?",
       (inline(tag_for("category.name")), inline(tag_for("category.description")), s["pub_cat"]))
    ex("UPDATE tags SET name=? WHERE name='alpha'", (inline(tag_for("tag.name")),))
    ex("UPDATE comments SET body=? WHERE id=?", (multi(tag_for("comment.body")), s["c1"]))
    ex("UPDATE comments SET body=? WHERE id=?", (inline(tag_for("comment.reply")), s["c2"]))
    ex("UPDATE users SET display_name=?, bio=?, editor_title=? WHERE id=?",
       (inline(tag_for("user.display_name")), multi(tag_for("user.bio")),
        inline(tag_for("user.editor_title")), s["editor_uid"]))
    ex("UPDATE users SET username=? WHERE id=?", (inline(tag_for("user.username")), s["outsider_uid"]))
    ex("UPDATE lists SET name=? WHERE id=?", (inline(tag_for("list.name")), s["lid"]))
    ex("UPDATE groups SET name=?, description=? WHERE id=?",
       (inline(tag_for("group.name")), inline(tag_for("group.description")), s["gid"]))
    ex("UPDATE editor_applications SET message=?", (multi(tag_for("application.message")),))
    for key, val in (("site_name", inline(tag_for("setting.site_name"))),
                     ("site_description", inline(tag_for("setting.site_description"))),
                     ("about_content", multi(tag_for("setting.about_content")))):
        ex("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, val))
    con.commit()
    con.close()
    # an anonymous LXMF submission as logged for the admin panel
    m.log_lxmf_submission("e" * 32, None, inline(tag_for("lxmf.category_text")),
                          inline(tag_for("lxmf.title")), "rejected",
                          inline(tag_for("lxmf.reason")))


CHECKS = [  # (suffix present in raw output, literal that must be rendered, label)
    ("RED", lambda t: f"Ff00{t}RED", "formatting code applied"),
    ("BS", lambda t: f"\\{t}BS", "backslash swallowed"),
    ("HID", lambda t: f"#{t}HID", "line hidden as Micron comment"),
    ("DASH", lambda t: f"-{t}DASH", "line replaced by divider"),
    ("HEAD", lambda t: f">{t}HEAD", "line turned into heading"),
    ("LT", lambda t: f"<{t}LT", "'<' eaten (section depth reset)"),
    ("LEAD", lambda t: f"\\{t}LEAD", "leading backslash eaten"),
]


def visible_text(rendered):
    """What the reader sees, with prefilled form fields decoded the way the
    page decodes them on save (› back to >, ⏎ back to a line break)."""
    fields = "".join(f.get("data", "").replace("\u203a", ">").replace("\u23ce", "\n")
                     for f in rendered.fields)
    return rendered.plain + "".join(l[0] for l in rendered.links) + fields


def check_page(raw, rendered, field_of):
    violations = []
    text = visible_text(rendered)
    for label, target, _f in rendered.links:
        if "evil" in (target or ""):
            violations.append(("*", f"injected link -> {target}"))
    if "session=" in rendered.plain:
        violations.append(("*", "session token visible as text (broken link)"))
    for tag, field in field_of.items():
        if tag not in raw:
            continue
        for suffix, literal, what in CHECKS:
            if f"{tag}{suffix}" in raw and literal(tag) not in text:
                violations.append((field, what))
        if f"{tag}A" in raw and not (f"]{tag}A[" in text or f"){tag}A(" in text):
            violations.append((field, "']' broke a link label"))
        for h in rendered.header_texts:
            if f"{tag}HEAD" in h:
                violations.append((field, "user line rendered as heading"))
        for fld in rendered.fields:
            data = fld.get("data", "")
            if tag in data:
                if f"{tag}A" in data and f"{tag}BS" not in data:
                    violations.append((field, f"form field '{fld['name']}' truncated"))
                if f"{tag}HID" in raw and f"{tag}LEAD" not in data and f"{tag}BS" in data:
                    violations.append((field, f"form field '{fld['name']}' lost lines"))
    return violations


def collect(extra_pages=None):
    app = harness.make_sandbox()
    try:
        m = harness.load_main(app)
        s = seed.seed(m)
        seed_hostile(m, s)
        field_of = {t: f for f, t in FIELDS.items()}
        role_env = {
            "anon": {},
            "user": {"var_session": s["tok_user"]},
            "editor": {"var_session": s["tok_editor"]},
            "outsider": {"var_session": s["tok_outsider"]},
            "admin": {"var_session": s["tok_admin"]},
        }
        params = smoke_pages.page_params(s)
        params["search.mu"] = [{"field_query": inline("Q99")}]
        field_of["Q99"] = "search.query"
        params["admin/categories.mu"] = params.get("admin/categories.mu", []) + [{"var_cid": str(s["pub_cat"])}]
        pages = sorted(os.path.relpath(p, app) for p in
                       glob.glob(os.path.join(app, "*.mu")) + glob.glob(os.path.join(app, "admin", "*.mu")))
        pages = [p for p in pages if p != "logout.mu"]
        results = {}
        failures = []
        for page in pages:
            for extra in [{}] + params.get(page, []):
                for role, env0 in role_env.items():
                    env = dict(env0)
                    env.update(extra)
                    rc, out, err = harness.run_page(app, page, env)
                    if rc != 0 or "Traceback" in err:
                        failures.append((page, role, extra, err.strip()[-400:]))
                        continue
                    rendered = render(out)
                    for field, what in check_page(out, rendered, field_of):
                        results.setdefault((field, what), set()).add(f"{page} [{role}]")
        return results, failures
    finally:
        harness.cleanup_sandbox(app)


@unittest.skipUnless(HAVE_PARSER, "nomadnet (Micron parser) not installed")
class HostileContentTests(unittest.TestCase):

    def test_no_violations(self):
        results, failures = collect()
        self.assertEqual(failures, [], "pages crashed on hostile content")
        report = "\n".join(f"{field}: {what}  ({len(where)}x, e.g. {sorted(where)[0]})"
                           for (field, what), where in sorted(results.items()))
        self.assertEqual(results, {}, "\n" + report)


if __name__ == "__main__":
    if "--report" in sys.argv:
        results, failures = collect()
        for page, role, extra, err in failures:
            print(f"CRASH {page} [{role}] {json.dumps(extra)}\n{err}")
        for (field, what), where in sorted(results.items()):
            print(f"{field:32s} {what:40s} {len(where):3d}x  e.g. {', '.join(sorted(where)[:3])}")
        print(f"\n{len(results)} distinct violations, {len(failures)} crashes")
    else:
        unittest.main(verbosity=2)
