#!/usr/bin/env python3
"""Smaller hardening fixes: wipe leaves nothing in the WAL, no sender
addresses in bot logs, constant-time password check, bounded pin duration,
literal % and _ in search, deep comment threads don't crash the page.

Run: python3 tests/test_hardening.py
"""
import glob
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from test_critical import SandboxCase, HAVE_LXMF, FakeMessage  # noqa: E402

MARK = b"WIPEMARK"


class WipeTests(SandboxCase):

    def fill(self):
        for i in range(30):
            self.m.create_article(self.s["pub_cat"], f"WIPEMARK title {i}", "", "WIPEMARK body " * 50,
                                  "", "self", "", self.s["editor_uid"], None, ["wipemarktag"], True)
        self.m.log_lxmf_submission("ab" * 16, None, "Local", "WIPEMARK lxmf", "published", "")

    def db_files_hits(self):
        return {os.path.basename(f): open(f, "rb").read().count(MARK)
                for f in glob.glob(self.m.DB_PATH + "*")}

    def test_wipe_leaves_nothing_while_another_process_has_db_open(self):
        other = sqlite3.connect(self.m.DB_PATH)      # e.g. the LXMF bot process
        other.execute("PRAGMA journal_mode=WAL")
        other.execute("SELECT 1").fetchall()
        try:
            self.fill()
            ok, msg = self.m.perform_full_wipe("node wiped")
            self.assertTrue(ok)
            self.assertEqual(msg, "Wipe complete.")
            hits = self.db_files_hits()
            self.assertEqual(sum(hits.values()), 0, hits)
            wal = self.m.DB_PATH + "-wal"
            if os.path.exists(wal):
                self.assertEqual(os.path.getsize(wal), 0)
        finally:
            other.close()

    def test_wipe_reports_when_wal_cannot_be_cleared(self):
        self.fill()
        reader = sqlite3.connect(self.m.DB_PATH, isolation_level=None)
        reader.execute("BEGIN")
        reader.execute("SELECT COUNT(*) FROM articles").fetchall()   # holds a read snapshot
        orig = self.m._checkpoint_truncate_wal
        self.m._checkpoint_truncate_wal = lambda con: orig(con, attempts=2, delay=0.01)
        try:
            ok, msg = self.m.perform_full_wipe("node wiped")
        finally:
            self.m._checkpoint_truncate_wal = orig
            reader.execute("ROLLBACK")
            reader.close()
        self.assertTrue(ok)                  # the data itself is deleted
        self.assertIn("could not be truncated", msg)

    def test_wipe_still_leaves_working_site(self):
        ok, _ = self.m.perform_full_wipe("bye")
        self.assertTrue(ok)
        rc, out, err = harness.run_page(self.app, "index.mu")
        self.assertEqual(rc, 0, err)
        self.assertIn("Node Wiped", out)


@unittest.skipUnless(HAVE_LXMF, "rns/lxmf not installed")
class BotLogTests(SandboxCase):

    def test_no_sender_address_in_logs(self):
        bot = self.load_bot()
        logged = []
        orig = bot.RNS.log
        bot.RNS.log = lambda msg, level=None: logged.append(str(msg))
        try:
            sender = "9c" * 16
            bot.lxmf_delivery(FakeMessage(sender, "HELP", True))
            bot.lxmf_delivery(FakeMessage(sender, "Local/-/T/-/B/-/", True))
        finally:
            bot.RNS.log = orig
        self.assertTrue(logged)
        for line in logged:
            self.assertNotIn(sender, line)


class PasswordCompareTests(SandboxCase):

    def test_check_password_constant_time_and_correct(self):
        h, salt = self.m.hash_password("secret")
        calls = []
        real = self.m.hmac.compare_digest
        self.m.hmac.compare_digest = lambda a, b: calls.append(1) or real(a, b)
        try:
            self.assertTrue(self.m.check_password("secret", h, salt))
            self.assertFalse(self.m.check_password("Secret", h, salt))
            self.assertFalse(self.m.check_password("secret", "", salt))   # identity-only account
            self.assertFalse(self.m.check_password("secret", None, salt))
        finally:
            self.m.hmac.compare_digest = real
        self.assertEqual(len(calls), 4)


class PinTests(SandboxCase):

    def pin(self, days):
        rc, out, err = harness.run_page(self.app, "edit_article.mu", {
            "var_session": self.s["tok_editor"], "var_id": str(self.s["a_pub"]),
            "var_action": "pin", "var_days": days})
        self.assertEqual(rc, 0, err)
        return out, self.m.get_article(self.s["a_pub"])["pinned_until"]

    def test_bounds(self):
        from datetime import datetime, timedelta
        now = datetime.utcnow()
        for days, expect in (("999999999", 30), ("-5", 1), ("abc", 1), ("3", 3), ("30", 30), ("31", 30)):
            out, until = self.pin(days)
            got = datetime.strptime(until[:19], "%Y-%m-%dT%H:%M:%S")
            self.assertAlmostEqual((got - now).total_seconds() / 86400, expect, delta=0.01, msg=days)
            self.assertIn(f"Pinned for {expect} day(s).", out)


class SearchTests(SandboxCase):

    def titles(self, q):
        return {a["title"] for a in self.m.search_articles(None, q)}

    def test_wildcards_are_literal(self):
        for t in ("1000 things", "100% sure", "a_b", "axb"):
            self.m.create_article(self.s["pub_cat"], t, "", "x", "", "self", "",
                                  self.s["editor_uid"], None, [], True)
        self.assertEqual(self.titles("100%"), {"100% sure"})
        self.assertEqual(self.titles("a_b"), {"a_b"})
        self.assertIn("1000 things", self.titles("1000"))
        self.assertEqual(self.titles("%"), {"100% sure"})

    def test_backslash_and_backtick(self):
        self.m.create_article(self.s["pub_cat"], "C:\\temp it's", "", "x", "", "self", "",
                              self.s["editor_uid"], None, [], True)
        self.assertEqual(self.titles("C:\\temp"), {"C:\\temp it's"})
        self.assertEqual(self.titles("it`s"), {"C:\\temp it's"})   # stored with ` replaced

    def test_visibility_unchanged(self):
        self.assertEqual(self.titles("Secret"), set())
        editor = self.m.get_user_by_id(self.s["editor_uid"])
        self.assertIn("Secret news", {a["title"] for a in self.m.search_articles(editor, "Secret")})


class DeepThreadTests(SandboxCase):

    def test_very_deep_reply_chain_renders(self):
        con = self.m.get_db()
        parent = self.s["c2"]
        for i in range(1500):
            cur = con.execute("INSERT INTO comments(article_id,parent_id,user_id,body,created_at) "
                              "VALUES(?,?,?,?,datetime('now'))",
                              (self.s["a_pub"], parent, self.s["user_uid"], f"deep {i}"))
            parent = cur.lastrowid
        con.commit()
        con.close()
        rc, out, err = harness.run_page(self.app, "article.mu", {"var_id": str(self.s["a_pub"])})
        self.assertEqual(rc, 0, err[-500:])
        self.assertIn("deep 1499", out)
        self.assertLess(out.index("deep 0"), out.index("deep 1499"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
