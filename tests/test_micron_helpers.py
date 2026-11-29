#!/usr/bin/env python3
"""Micron output helpers (mu, mu_block, mu_label, mu_field/form_text) and
the page behaviour built on them — verified with the real NomadNet parser.

Run: python3 tests/test_micron_helpers.py   (needs nomadnet)
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from micron_render import HAVE_PARSER, render  # noqa: E402
from test_critical import SandboxCase  # noqa: E402

TRICKY = [
    "plain", "#comment?", "-dash", "--", ">heading?", ">>x", "<reset", "\\back\\slash\\",
    "a `Ff00red`f b", "`[x`:/page/evil.mu]", "C:\\temp\\new", "]bracket[", "a > b -> c",
    "trailing\\", "`", "\\`", "  leading spaces", "#!c=0", "`=", "-\u2500", "emoji 📌 ok",
]


@unittest.skipUnless(HAVE_PARSER, "nomadnet (Micron parser) not installed")
class HelperTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.app = harness.make_sandbox()
        cls.m = harness.load_main(cls.app)

    @classmethod
    def tearDownClass(cls):
        harness.cleanup_sandbox(cls.app)

    def test_mu_renders_verbatim(self):
        for s in TRICKY:
            r = render(self.m.mu(s))
            self.assertEqual(r.plain.rstrip("\n"), s, repr(s))
            self.assertEqual(r.links, [], repr(s))
            self.assertEqual(r.dividers, 0, repr(s))
            self.assertEqual(r.header_texts, [], repr(s))

    def test_mu_after_heading_markers(self):
        for s in TRICKY:
            r = render(">>" + self.m.mu(s))
            self.assertEqual(len(r.header_texts), 1, repr(s))
            self.assertEqual(r.header_texts[0].strip(), s.strip(), repr(s))

    def test_mu_single_line(self):
        self.assertEqual(render(self.m.mu("a\nb\r\nc")).plain.rstrip("\n"), "a b c")

    def test_mu_block_renders_every_line(self):
        text = "\n".join(TRICKY)
        r = render(self.m.mu_block(text))
        self.assertEqual(r.plain.rstrip("\n"), text)
        self.assertEqual((r.links, r.dividers, r.header_texts), ([], 0, []))
        self.assertEqual(self.m.mu_lines("a\nb"), ["a", "b"])

    def test_mu_label_keeps_link_intact(self):
        for s in TRICKY:
            r = render(f"`[{self.m.mu_label(s)}`:/page/a.mu`id=1|session=TOK]")
            self.assertEqual(len(r.links), 1, repr(s))
            label, target, fields = r.links[0]
            self.assertEqual(target, ":/page/a.mu", repr(s))
            self.assertEqual(fields, ["id=1", "session=TOK"], repr(s))
            self.assertNotIn("session", r.plain, repr(s))

    def test_mu_field_roundtrip(self):
        for s in TRICKY + ["multi\nline\n>quoted\n", "x>y>z"]:
            r = render(f"`<40|f`{self.m.mu_field(s)}>")
            self.assertEqual(len(r.fields), 1, repr(s))
            back = self.m.form_text(r.fields[0]["data"], multiline=True)
            self.assertEqual(back, s.replace("`", "'"), repr(s))
        self.assertEqual(self.m.form_text("a\u23ceb"), "a b")       # single-line field

    def test_messages_escaped(self):
        import io
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.m.success("Added to #list `[x`:/page/evil.mu]")
        r = render(buf.getvalue())
        self.assertEqual(r.links, [])
        self.assertIn("Added to #list `[x`:/page/evil.mu]", r.plain)

    def test_safe_color_and_lxmf_link(self):
        self.assertEqual(self.m.safe_color("f0A"), "f0A")
        for bad in ("f00`[x", "ff", "", None, "zzz"):
            self.assertEqual(self.m.safe_color(bad), "777")
        self.assertEqual(render(self.m.lxmf_link("not`[an`:/x]")).links, [])
        self.assertEqual(render(self.m.lxmf_link("A" * 32)).links[0][1], "lxmf://" + "a" * 32)


@unittest.skipUnless(HAVE_PARSER, "nomadnet (Micron parser) not installed")
class PageRoundtripTests(SandboxCase):
    """Submitting a prefilled form unchanged must store exactly what was
    there — before, > truncated and line breaks broke the field."""

    def run_page(self, rel, env):
        rc, out, err = harness.run_page(self.app, rel, env)
        self.assertEqual(rc, 0, err)
        return out

    def fields_of(self, out):
        return {f["name"]: f["data"] for f in render(out).fields}

    def test_edit_article_unchanged_save_is_lossless(self):
        aid = self.s["a_pub"]
        con = self.m.get_db()
        con.execute("UPDATE articles SET title=?, teaser=?, body=?, sources=? WHERE id=?",
                    ("A > B -> C", "x>y", "Para 1\n\n- point\n> quote\n#tag line", "src 1\nsrc 2", aid))
        con.commit()
        con.close()
        tok = self.s["tok_editor"]
        out = self.run_page("edit_article.mu", {"var_session": tok, "var_id": str(aid)})
        f = self.fields_of(out)
        env = {"var_session": tok, "var_id": str(aid), "var_action": "save", "var_author": "self"}
        env.update({f"field_{k}": v for k, v in f.items()})
        out = self.run_page("edit_article.mu", env)
        self.assertIn("Article updated.", out)
        art = self.m.get_article(aid)
        self.assertEqual(art["title"], "A > B -> C")
        self.assertEqual(art["teaser"], "x>y")
        self.assertEqual(art["body"], "Para 1\n\n- point\n> quote\n#tag line")
        self.assertEqual(art["sources"], "src 1\nsrc 2")
        # and the article page shows every line of it
        page = render(self.run_page("article.mu", {"var_id": str(aid)}))
        for line in ("- point", "> quote", "#tag line"):
            self.assertIn(line, page.plain)

    def test_edit_keeps_author_name_of_other_author(self):
        aid = self.s["a_other"]
        tok = self.s["tok_admin"]       # the editor has no rights in that category
        out = self.run_page("edit_article.mu", {"var_session": tok, "var_id": str(aid)})
        f = self.fields_of(out)
        self.assertEqual(f.get("author_name"), "Guest Writer")
        env = {"var_session": tok, "var_id": str(aid), "var_action": "save", "var_author": "other"}
        env.update({f"field_{k}": v for k, v in f.items()})
        self.run_page("edit_article.mu", env)
        self.assertEqual(self.m.get_article(aid)["author_name"], "Guest Writer")

    def test_edit_author_mode_whitelisted(self):
        aid = self.s["a_pub"]
        env = {"var_session": self.s["tok_editor"], "var_id": str(aid), "var_action": "save",
               "var_author": "evil", "field_title": "T", "field_body": "B"}
        self.run_page("edit_article.mu", env)
        self.assertEqual(self.m.get_article(aid)["author_mode"], "self")

    def test_about_and_profile_roundtrip(self):
        self.m.set_setting("about_content", "Line > 1\n-dash\n#hash")
        tok = self.s["tok_admin"]
        f = self.fields_of(self.run_page("about.mu", {"var_session": tok}))
        self.run_page("about.mu", {"var_session": tok, "var_action": "save", "field_content": f["content"]})
        self.assertEqual(self.m.get_setting("about_content"), "Line > 1\n-dash\n#hash")
        uid = self.s["user_uid"]
        self.m.update_profile(uid, "Me > you", "bio 1\n>bio 2")
        tok = self.s["tok_user"]
        f = self.fields_of(self.run_page("profile.mu", {"var_session": tok, "var_uid": str(uid)}))
        self.run_page("profile.mu", {"var_session": tok, "var_uid": str(uid), "var_action": "save",
                                     "field_display_name": f["display_name"], "field_bio": f["bio"]})
        u = self.m.get_user_by_id(uid)
        self.assertEqual((u["display_name"], u["bio"]), ("Me > you", "bio 1\n>bio 2"))

    def test_search_query_with_gt(self):
        out = self.run_page("search.mu", {"field_query": "a > b"})
        self.assertEqual(self.fields_of(out)["query"].replace("\u203a", ">"), "a > b")
        self.assertIn('Results for "a > b"', render(out).plain)

    def test_nested_comment_indent_and_formatting(self):
        out = self.run_page("article.mu", {"var_id": str(self.s["a_pub"]),
                                           "var_session": self.s["tok_user"]})
        r = render(out)
        depth = {}
        for text, d in r.lines:
            if text.startswith(("user1", "editor")) and text not in depth:
                depth[text.split()[0]] = d
        self.assertGreater(depth["editor"], depth["user1"])     # the reply is indented
        self.assertNotIn("`!", r.plain)                          # bold markup applied, not shown
        self.assertNotIn("`[", r.plain)                          # vote/reply links intact
        # the comment form after the thread is back at the section's depth
        form_depth = [d for t, d in r.lines if t.startswith("Post a Comment")]
        self.assertEqual(form_depth, [2])

    def test_deep_threads_capped(self):
        parent = self.s["c2"]
        for i in range(10):
            parent = self.m.create_comment(self.s["a_pub"], parent, self.s["user_uid"], f"deep {i}")
        r = render(self.run_page("article.mu", {"var_id": str(self.s["a_pub"])}))
        self.assertLessEqual(max(d for _t, d in r.lines), 2 + 6)

    def test_share_copy_text_has_real_path(self):
        out = self.run_page("share.mu", {"var_id": str(self.s["a_pub"])})
        self.assertIn(f":/page/news/article.mu`id={self.s['a_pub']}", render(out).plain)

    def test_category_color_and_visibility_whitelisted(self):
        tok = self.s["tok_admin"]
        cid = self.s["other_cat"]
        self.run_page("admin/categories.mu", {"var_session": tok, "var_cid": str(cid), "var_action": "save",
                                              "var_color": "f00`[x", "var_vis": "everyone",
                                              "field_name": "Other", "field_description": "", "field_icon": "*"})
        cat = self.m.get_category(cid)
        self.assertEqual(cat["visibility"], "public")
        self.assertRegex(cat["color"], r"^[0-9a-fA-F]{3}$")

    def test_write_article_author_whitelist(self):
        out = self.run_page("write_article.mu", {"var_session": self.s["tok_editor"],
                                                 "var_category": str(self.s["pub_cat"]),
                                                 "var_author": "x]`[evil`:/page/evil.mu]"})
        r = render(out)
        self.assertIn("I am the author", r.plain + "".join(l[0] for l in r.links))
        self.assertFalse(any("evil" in (l[1] or "") for l in r.links))


if __name__ == "__main__":
    unittest.main(verbosity=2)
