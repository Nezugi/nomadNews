#!/usr/bin/env python3
"""LXMF address linking with proof of ownership (VERIFY codes).

Run: python3 tests/test_lxmf_linking.py   (bot tests need rns + lxmf)
"""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from test_critical import SandboxCase, HAVE_LXMF  # noqa: E402

A = "a1" * 16
B = "b2" * 16


class LinkingCoreTests(SandboxCase):

    def user(self, key):
        return self.m.get_user_by_id(self.s[key])

    def test_normalize(self):
        n = self.m.normalize_lxmf_address
        self.assertEqual(n(""), "")
        self.assertEqual(n("  <" + A.upper() + ">  "), A)
        self.assertEqual(n(":".join(A[i:i + 2] for i in range(0, 32, 2))), A)
        for bad in ("xyz", A[:-1], A + "0", "`Ff00evil`f", "g" * 32):
            self.assertIsNone(n(bad), bad)

    def test_code_is_64bit_stable_and_renewable(self):
        uid = self.s["user_uid"]
        c1 = self.m.get_lxmf_verify_code(uid)
        self.assertRegex(c1, r"^[0-9a-f]{16}$")
        self.assertEqual(self.m.get_lxmf_verify_code(uid), c1)
        c2 = self.m.get_lxmf_verify_code(uid, renew=True)
        self.assertNotEqual(c1, c2)
        ok, _ = self.m.link_lxmf_address(A, c1)          # old code no longer valid
        self.assertFalse(ok)

    def test_link_and_single_use(self):
        code = self.m.get_lxmf_verify_code(self.s["user_uid"])
        ok, msg = self.m.link_lxmf_address(A, code)
        self.assertTrue(ok, msg)
        self.assertIn("user1", msg)
        self.assertEqual(self.m.verified_lxmf_address(self.user("user_uid")), A)
        self.assertEqual(self.m.find_user_by_lxmf_address(A)["id"], self.s["user_uid"])
        ok, _ = self.m.link_lxmf_address(B, code)         # single use
        self.assertFalse(ok)
        self.assertEqual(self.m.verified_lxmf_address(self.user("user_uid")), A)

    def test_expired_code_rejected_and_replaced(self):
        uid = self.s["user_uid"]
        code = self.m.get_lxmf_verify_code(uid)
        con = self.m.get_db()
        con.execute("UPDATE users SET lxmf_verify_code_at='2020-01-01T00:00:00' WHERE id=?", (uid,))
        con.commit()
        con.close()
        ok, msg = self.m.link_lxmf_address(A, code)
        self.assertFalse(ok)
        self.assertIn("expired", msg)
        self.assertNotEqual(self.m.get_lxmf_verify_code(uid), code)

    def test_malformed_codes(self):
        for code in ("", "short", "z" * 16, "' OR 1=1 --"):
            ok, _ = self.m.link_lxmf_address(A, code)
            self.assertFalse(ok, code)

    def test_relinking_moves_address(self):
        self.m.link_lxmf_address(A, self.m.get_lxmf_verify_code(self.s["user_uid"]))
        self.m.link_lxmf_address(A, self.m.get_lxmf_verify_code(self.s["editor_uid"]))
        self.assertEqual(self.m.verified_lxmf_address(self.user("user_uid")), "")
        self.assertEqual(self.m.find_user_by_lxmf_address(A)["id"], self.s["editor_uid"])

    def test_unverified_address_is_ignored_everywhere(self):
        con = self.m.get_db()
        con.execute("UPDATE users SET lxmf_address=?, lxmf_verified=0 WHERE id=?", (A, self.s["user_uid"]))
        con.commit()
        con.close()
        self.assertIsNone(self.m.find_user_by_lxmf_address(A))
        ok, msg = self.m.web_subscribe_toggle(self.user("user_uid"), self.s["pub_cat"], True)
        self.assertFalse(ok)
        self.assertIn("Link your LXMF address", msg)
        self.assertFalse(self.m.is_subscribed(A, self.s["pub_cat"]))

    def test_verified_address_web_subscribe(self):
        self.m.link_lxmf_address(A, self.m.get_lxmf_verify_code(self.s["user_uid"]))
        ok, msg = self.m.web_subscribe_toggle(self.user("user_uid"), self.s["pub_cat"], True)
        self.assertTrue(ok, msg)
        self.assertTrue(self.m.is_subscribed(A, self.s["pub_cat"]))

    def test_unlink(self):
        self.m.link_lxmf_address(A, self.m.get_lxmf_verify_code(self.s["user_uid"]))
        self.m.unlink_lxmf_address(self.s["user_uid"])
        self.assertIsNone(self.m.find_user_by_lxmf_address(A))

    def test_update_profile_no_longer_touches_address(self):
        self.m.link_lxmf_address(A, self.m.get_lxmf_verify_code(self.s["user_uid"]))
        self.m.update_profile(self.s["user_uid"], "New Name", "bio")
        u = self.user("user_uid")
        self.assertEqual(u["display_name"], "New Name")
        self.assertEqual(self.m.verified_lxmf_address(u), A)

    def test_schema_flag_not_in_backup(self):
        data = self.m.build_backup_data()
        self.assertFalse(any(r["key"].startswith("schema_") for r in data["settings"]))


class MigrationTests(unittest.TestCase):
    """An install with the OLD schema and free-text addresses upgrades."""

    @unittest.skipIf(sqlite3.sqlite_version_info < (3, 35, 0), "needs SQLite >= 3.35 (DROP COLUMN)")
    def test_old_database_is_migrated(self):
        app = harness.make_sandbox()
        try:
            m = harness.load_main(app)                       # creates schema
            db = m.DB_PATH
            con = sqlite3.connect(db)
            # rebuild the real pre-upgrade state: old users table without
            # the new columns, no migration flag, free-text addresses
            for col in ("lxmf_verified", "lxmf_verify_code", "lxmf_verify_code_at"):
                con.execute(f"ALTER TABLE users DROP COLUMN {col}")
            con.execute("DELETE FROM settings WHERE key='schema_lxmf_address_v1'")
            rows = [("valid", " <" + A.upper() + "> "), ("injected", "`Ff00`[x`:/page/evil.mu]"),
                    ("garbage", "not an address"), ("empty", "")]
            for name, addr in rows:
                con.execute("INSERT INTO users(username,pw_hash,pw_salt,lxmf_address) "
                            "VALUES(?,?,?,?)", (name, "", "", addr))
            con.commit()
            con.close()
            m2 = harness.load_main(app, "nn_main_migrated")    # init_db runs migration
            con = sqlite3.connect(db)
            got = dict(con.execute("SELECT username, lxmf_address FROM users WHERE username IN "
                                   "('valid','injected','garbage','empty')").fetchall())
            ver = dict(con.execute("SELECT username, lxmf_verified FROM users WHERE username IN "
                                   "('valid','injected','garbage','empty')").fetchall())
            con.close()
            self.assertEqual(got, {"valid": A, "injected": "", "garbage": "", "empty": ""})
            self.assertEqual(set(ver.values()), {0})            # nothing grandfathered as verified
            self.assertIsNone(m2.find_user_by_lxmf_address(A))
            # migration runs once only: a later manual value is left alone
            con = sqlite3.connect(db)
            con.execute("UPDATE users SET lxmf_address='keep me' WHERE username='garbage'")
            con.commit()
            con.close()
            harness.load_main(app, "nn_main_again")
            con = sqlite3.connect(db)
            self.assertEqual(con.execute("SELECT lxmf_address FROM users WHERE username='garbage'")
                             .fetchone()[0], "keep me")
            con.close()
        finally:
            harness.cleanup_sandbox(app)


class PageTests(SandboxCase):

    def page(self, rel, role=None, **v):
        env = {"var_session": self.s[f"tok_{role}"]} if role else {}
        env.update({f"var_{k}": str(val) for k, val in v.items()})
        rc, out, err = harness.run_page(self.app, rel, env)
        self.assertEqual(rc, 0, err)
        return out

    def test_own_profile_shows_code_others_dont(self):
        self.m.set_setting("lxmf_bot_address", "c3" * 16)
        out = self.page("profile.mu", "user", uid=self.s["user_uid"])
        code = self.m.get_lxmf_verify_code(self.s["user_uid"])
        self.assertIn(f"`!VERIFY/-/{code}`!", out)
        self.assertIn("lxmf://" + "c3" * 16, out)
        self.assertNotIn("|lxmf`", out)                           # free-text field is gone
        for role in (None, "editor", "admin"):
            other = self.page("profile.mu", role, uid=self.s["user_uid"])
            self.assertNotIn(code, other, role)

    def test_new_code_action(self):
        old = self.m.get_lxmf_verify_code(self.s["user_uid"])
        out = self.page("profile.mu", "user", uid=self.s["user_uid"], action="new_lxmf_code")
        new = self.m.get_lxmf_verify_code(self.s["user_uid"])
        self.assertNotEqual(old, new)
        self.assertIn(new, out)

    def test_profile_shows_only_verified_address(self):
        con = self.m.get_db()
        con.execute("UPDATE users SET lxmf_address=?, lxmf_verified=0 WHERE id=?", (A, self.s["user_uid"]))
        con.commit()
        con.close()
        self.assertNotIn(A, self.page("profile.mu", None, uid=self.s["user_uid"]))
        own = self.page("profile.mu", "user", uid=self.s["user_uid"])
        self.assertIn("Previously entered, not verified (not used): " + A, own)
        self.m.link_lxmf_address(A, self.m.get_lxmf_verify_code(self.s["user_uid"]))
        self.assertIn("lxmf://" + A, self.page("profile.mu", None, uid=self.s["user_uid"]))

    def test_unlink_action(self):
        self.m.link_lxmf_address(A, self.m.get_lxmf_verify_code(self.s["user_uid"]))
        out = self.page("profile.mu", "user", uid=self.s["user_uid"], action="unlink_lxmf")
        self.assertIn("LXMF address unlinked.", out)
        self.assertIsNone(self.m.find_user_by_lxmf_address(A))

    def test_unlink_only_for_self(self):
        self.m.link_lxmf_address(A, self.m.get_lxmf_verify_code(self.s["user_uid"]))
        self.page("profile.mu", "editor", uid=self.s["user_uid"], action="unlink_lxmf")
        self.assertIsNotNone(self.m.find_user_by_lxmf_address(A))

    def test_save_profile_still_works(self):
        rc, out, err = harness.run_page(self.app, "profile.mu", {
            "var_session": self.s["tok_user"], "var_uid": str(self.s["user_uid"]), "var_action": "save",
            "field_display_name": "Disp", "field_bio": "Hello", "field_lxmf": "`Ff00evil"})
        self.assertEqual(rc, 0, err)
        self.assertIn("Profile updated.", out)
        self.assertNotIn("evil", out)

    def test_category_pages_subscribe_hint(self):
        out = self.page("categories.mu", "user")
        self.assertIn("Link your LXMF address on your profile to subscribe.", out)
        self.m.link_lxmf_address(A, self.m.get_lxmf_verify_code(self.s["user_uid"]))
        out = self.page("categories.mu", "user")
        self.assertIn("action=web_subscribe", out)
        out = self.page("category.mu", "user", id=self.s["pub_cat"], action="web_subscribe")
        self.assertIn("Subscribed to", out)
        self.assertTrue(self.m.is_subscribed(A, self.s["pub_cat"]))

    def test_limits_page_has_verify_group(self):
        out = self.page("admin/limits.mu", "admin")
        self.assertIn("LXMF Address Linking", out)


@unittest.skipUnless(HAVE_LXMF, "rns/lxmf not installed")
class BotTests(SandboxCase):

    def setUp(self):
        super().setUp()
        self.bot = self.load_bot()

    def send(self, sender_hex, text):
        return self.bot.process_message(text, bytes.fromhex(sender_hex))

    def test_verify_command_links_sender(self):
        code = self.m.get_lxmf_verify_code(self.s["admin_uid"])
        reply = self.send(A, f"VERIFY/-/{code}")
        self.assertIn("now linked", reply)
        self.assertEqual(self.m.find_user_by_lxmf_address(A)["id"], self.s["admin_uid"])
        # and BACKUP now works for that admin
        self.assertTrue(self.send(A, "BACKUP").startswith("Backup "))

    def test_verify_case_insensitive_prefix_and_code(self):
        code = self.m.get_lxmf_verify_code(self.s["user_uid"])
        self.assertIn("now linked", self.send(A, f"verify/-/ {code.upper()} "))

    def test_unverified_backup_explains_verify(self):
        reply = self.send(A, "BACKUP")
        self.assertIn("VERIFY", reply)

    def test_guessing_is_rate_limited(self):
        for i in range(5):
            self.assertIn("Unknown or expired", self.send(A, f"VERIFY/-/{i:016x}"))
        code = self.m.get_lxmf_verify_code(self.s["user_uid"])
        self.assertIn("Too many verification attempts", self.send(A, f"VERIFY/-/{code}"))
        self.assertIsNone(self.m.find_user_by_lxmf_address(A))

    def test_global_guess_limit(self):
        for n in range(60):
            self.send(f"{n + 1:032x}", f"VERIFY/-/{n:016x}")
        code = self.m.get_lxmf_verify_code(self.s["user_uid"])
        self.assertIn("Too many verification attempts", self.send(B, f"VERIFY/-/{code}"))

    def test_submission_attribution_requires_verification(self):
        con = self.m.get_db()
        con.execute("UPDATE users SET lxmf_address=?, lxmf_verified=0 WHERE id=?", (A, self.s["editor_uid"]))
        con.commit()
        con.close()
        self.send(A, "Local/-/Claimed/-/Body/-/")
        row = self.m.get_db().execute("SELECT submitted_by, author_mode FROM articles WHERE title='Claimed'").fetchone()
        self.assertNotEqual(row["submitted_by"], self.s["editor_uid"])
        self.assertEqual(row["author_mode"], "other")

    def test_help_mentions_verify(self):
        self.assertIn("VERIFY/-/<code>", self.send(A, "HELP"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
