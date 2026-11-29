#!/usr/bin/env python3
"""Permission / visibility fixes:
  * comment votes, deletes and replies are bound to the article whose
    category access was checked
  * review queue publish/reject only act on pending articles
  * restricted categories' names, article titles and tags don't leak via
    profile, editors list, reading lists, tag cloud or tag pages

Run: python3 tests/test_permissions.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from test_critical import SandboxCase  # noqa: E402


class PageCase(SandboxCase):

    def page(self, rel, role=None, **vars_):
        env = {}
        if role:
            env["var_session"] = self.s[f"tok_{role}"]
        for k, v in vars_.items():
            env[k if k.startswith(("var_", "field_")) else f"var_{k}"] = str(v)
        rc, out, err = harness.run_page(self.app, rel, env)
        self.assertEqual(rc, 0, err)
        self.assertNotIn("Traceback", err)
        return out


class CommentBindingTests(PageCase):

    def votes(self, cid):
        return self.count("SELECT COUNT(*) FROM comment_votes WHERE comment_id=?", (cid,))

    def test_vote_on_comment_of_other_article_refused(self):
        # user1 can't see the restricted category; tries to vote on its comment
        self.page("article.mu", "user", id=self.s["a_pub"], action="vote",
                  cid=self.s["c_secret"], value=1)
        self.assertEqual(self.votes(self.s["c_secret"]), 0)

    def test_vote_on_own_article_comment_works(self):
        before = self.votes(self.s["c2"])
        self.page("article.mu", "user", id=self.s["a_pub"], action="vote", cid=self.s["c2"], value=1)
        self.assertEqual(self.votes(self.s["c2"]), before + 1)

    def test_vote_on_deleted_comment_refused(self):
        self.m.delete_comment(self.s["c2"])
        before = self.votes(self.s["c2"])
        self.page("article.mu", "user", id=self.s["a_pub"], action="vote", cid=self.s["c2"], value=1)
        self.assertEqual(self.votes(self.s["c2"]), before)

    def test_moderator_cannot_delete_across_categories(self):
        # user1 becomes comment moderator of the public category only
        self.m.set_cat_perm(self.s["user_uid"], self.s["pub_cat"], 0, 0, 0, 0, 0, 0, 0, 1)
        self.assertTrue(self.m.can_moderate_comments(self.m.get_user_by_id(self.s["user_uid"]),
                                                     self.s["pub_cat"]))
        self.page("article.mu", "user", id=self.s["a_pub"], action="delete_comment",
                  cid=self.s["c_secret"])
        self.assertEqual(self.m.get_comment(self.s["c_secret"])["is_deleted"], 0)
        # ...but still can in their own category
        self.page("article.mu", "user", id=self.s["a_pub"], action="delete_comment", cid=self.s["c2"])
        self.assertEqual(self.m.get_comment(self.s["c2"])["is_deleted"], 1)

    def test_owner_delete_still_works(self):
        self.page("article.mu", "user", id=self.s["a_pub"], action="delete_comment", cid=self.s["c1"])
        self.assertEqual(self.m.get_comment(self.s["c1"])["is_deleted"], 1)

    def test_owner_delete_through_wrong_article_refused(self):
        self.page("article.mu", "user", id=self.s["a_other"], action="delete_comment", cid=self.s["c1"])
        self.assertEqual(self.m.get_comment(self.s["c1"])["is_deleted"], 0)

    def test_reply_with_foreign_parent_becomes_top_level_and_visible(self):
        out = self.page("article.mu", "user", id=self.s["a_other"], action="comment",
                        reply=self.s["c_secret"], field_body="cross reply")
        con = self.m.get_db()
        row = con.execute("SELECT * FROM comments WHERE body='cross reply'").fetchone()
        con.close()
        self.assertEqual(row["article_id"], self.s["a_other"])
        self.assertIsNone(row["parent_id"])
        self.assertIn("cross reply", out)

    def test_normal_reply_keeps_parent(self):
        self.page("article.mu", "user", id=self.s["a_pub"], action="comment",
                  reply=self.s["c1"], field_body="proper reply")
        con = self.m.get_db()
        row = con.execute("SELECT * FROM comments WHERE body='proper reply'").fetchone()
        con.close()
        self.assertEqual(row["parent_id"], self.s["c1"])


class ReviewQueueTests(PageCase):

    def status(self, key):
        return self.m.get_article(self.s[key])["status"]

    def test_reject_published_refused(self):
        published_at = self.m.get_article(self.s["a_pub"])["published_at"]
        out = self.page("review_queue.mu", "editor", action="reject", id=self.s["a_pub"])
        self.assertEqual(self.status("a_pub"), "published")
        self.assertIn("isn't waiting for review", out)
        self.assertEqual(self.m.get_article(self.s["a_pub"])["published_at"], published_at)

    def test_publish_withdrawn_or_rejected_refused(self):
        for key, st in (("a_withdrawn", "withdrawn"), ("a_rejected", "rejected")):
            self.page("review_queue.mu", "editor", action="publish", id=self.s[key])
            self.assertEqual(self.status(key), st)

    def test_republish_does_not_bump(self):
        con = self.m.get_db()
        con.execute("UPDATE articles SET published_at='2020-01-01T00:00:00' WHERE id=?", (self.s["a_pub"],))
        con.commit()
        con.close()
        before = "2020-01-01T00:00:00"
        self.page("review_queue.mu", "editor", action="publish", id=self.s["a_pub"])
        self.assertEqual(self.m.get_article(self.s["a_pub"])["published_at"], before)

    def test_pending_publish_and_reject_work(self):
        out = self.page("review_queue.mu", "editor", action="publish", id=self.s["a_pending"])
        self.assertIn("Article published.", out)
        self.assertEqual(self.status("a_pending"), "published")
        aid = self.m.create_article(self.s["pub_cat"], "P2", "", "x", "", "self", "",
                                    self.s["user_uid"], None, [], False)
        out = self.page("review_queue.mu", "editor", action="reject", id=aid, field_reason="no")
        self.assertIn("Article rejected.", out)
        self.assertEqual(self.m.get_article(aid)["status"], "rejected")

    def test_no_rights_still_no_effect(self):
        self.page("review_queue.mu", "outsider", action="publish", id=self.s["a_pending"])
        self.assertEqual(self.status("a_pending"), "pending")

    def test_admin_archive_restore_unchanged(self):
        self.page("admin/withdrawn_archive.mu", "admin", action="restore", id=self.s["a_withdrawn"])
        self.assertEqual(self.status("a_withdrawn"), "published")


class VisibilityTests(PageCase):

    def test_profile_hides_restricted_for_outsiders(self):
        for role in (None, "user", "outsider"):
            out = self.page("profile.mu", role, uid=self.s["editor_uid"])
            self.assertNotIn("Secret news", out, role)
            self.assertNotIn("Secret", out.split("Editor for:")[1].split("\n")[0], role)
            self.assertIn("Public news", out)
        for role in ("editor", "admin"):
            out = self.page("profile.mu", role, uid=self.s["editor_uid"])
            self.assertIn("Secret news", out, role)
            self.assertIn("Editor for: Secret", out, role)

    def test_editors_page_hides_restricted_for_outsiders(self):
        out = self.page("editors.mu", "outsider")
        self.assertNotIn("Secret", out)
        self.assertIn("Public news", out)
        out = self.page("editors.mu", "editor")
        self.assertIn("Secret news", out)

    def test_list_placeholder_for_unavailable_articles(self):
        lid = self.s["lid"]
        self.m.add_to_list(lid, self.s["a_secret"])   # user1 has no access to this category
        aid = self.m.create_article(self.s["pub_cat"], "Soon withdrawn", "", "x", "", "self", "",
                                    self.s["editor_uid"], None, [], True)
        self.m.add_to_list(lid, aid)
        self.m.withdraw_article(aid, self.s["editor_uid"], "x")
        out = self.page("list.mu", "user", id=lid)
        self.assertNotIn("Secret news", out)
        self.assertNotIn("Soon withdrawn", out)
        self.assertEqual(out.count("(article no longer available)"), 2)
        self.assertIn("Public news", out)
        # removing a placeholder entry still works
        self.page("list.mu", "user", id=lid, action="remove", aid=aid)
        self.assertFalse(self.m.is_in_list(lid, aid))

    def test_visible_tags(self):
        names = lambda u: {t["name"]: t["article_count"] for t in self.m.get_visible_tags(u)}
        anon = names(None)
        self.assertEqual(anon, {"alpha": 1, "beta": 1})              # no hush (restricted), no gamma (pending)
        editor = names(self.m.get_user_by_id(self.s["editor_uid"]))
        self.assertEqual(editor, {"alpha": 1, "beta": 1, "hush": 1})
        admin = names(self.m.get_user_by_id(self.s["admin_uid"]))
        self.assertEqual(admin, {"alpha": 1, "beta": 1, "hush": 1})

    def test_tag_cloud_and_tag_page(self):
        hush = [t for t in self.m.get_all_tags() if t["name"] == "hush"][0]["id"]
        gamma = [t for t in self.m.get_all_tags() if t["name"] == "gamma"][0]["id"]
        out = self.page("tags.mu")
        self.assertNotIn("hush", out)
        self.assertNotIn("gamma", out)
        for tid in (hush, gamma):
            out = self.page("tag.mu", None, id=tid)
            self.assertIn("Tag not found.", out)
            self.assertNotIn("#hush", out)
        out = self.page("tag.mu", "editor", id=hush)
        self.assertIn("#hush", out)
        self.assertIn("Secret news", out)

    def test_tag_count_includes_scheduled_once_due(self):
        aid = self.m.create_article(self.s["pub_cat"], "Tagged later", "", "x", "", "self", "",
                                    self.s["editor_uid"], "2099-01-01T00:00:00", ["future"], True)
        self.assertNotIn("future", {t["name"] for t in self.m.get_visible_tags(None)})
        con = self.m.get_db()
        con.execute("UPDATE articles SET publish_at='2000-01-01T00:00:00' WHERE id=?", (aid,))
        con.commit()
        con.close()
        self.m.promote_due_scheduled_articles()
        self.assertIn("future", {t["name"] for t in self.m.get_visible_tags(None)})


if __name__ == "__main__":
    unittest.main(verbosity=2)
