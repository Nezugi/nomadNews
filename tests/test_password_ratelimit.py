#!/usr/bin/env python3
"""Wrong-password lockout for LXMF direct publishing and MIRROR_EXPORT.

Run: python3 tests/test_password_ratelimit.py   (needs rns + lxmf)
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from test_critical import SandboxCase, HAVE_LXMF  # noqa: E402

PW = "correct-horse"


def sender(n):
    return bytes.fromhex(f"{n:032x}")


@unittest.skipUnless(HAVE_LXMF, "rns/lxmf not installed")
class PublishPasswordLockoutTests(SandboxCase):

    def setUp(self):
        super().setUp()
        self.bot = self.load_bot()
        self.m.set_lxmf_publish_password(PW)
        self.verify_calls = 0
        real = self.m.verify_lxmf_publish_password

        def counting(pw):
            self.verify_calls += 1
            return real(pw)
        self.m.verify_lxmf_publish_password = counting

    def publish(self, snd, pw, title="T"):
        return self.bot.process_message(f"{pw}/-/Local/-/{title}/-/Body/-/", snd)

    def published(self, title):
        return self.count("SELECT COUNT(*) FROM articles WHERE title=? AND status='published'", (title,))

    def test_correct_password_publishes(self):
        reply = self.publish(sender(1), PW, "OK1")
        self.assertIn("published", reply.lower())
        self.assertEqual(self.published("OK1"), 1)

    def test_sender_locked_after_five_wrong(self):
        for _ in range(5):
            self.assertIn("Wrong publish password", self.publish(sender(1), "nope"))
        calls_before = self.verify_calls
        reply = self.publish(sender(1), PW, "Locked")
        self.assertIn("Too many wrong publish password", reply)
        self.assertEqual(self.published("Locked"), 0)          # right password refused too
        self.assertEqual(self.verify_calls, calls_before)      # no PBKDF2 while locked
        # another sender is unaffected by the per-sender lock
        self.publish(sender(2), PW, "Other")
        self.assertEqual(self.published("Other"), 1)

    def test_successes_do_not_count(self):
        for i in range(8):
            self.publish(sender(1), PW, f"S{i}")
        self.assertIn("Wrong publish password", self.publish(sender(1), "nope"))

    def test_global_lock_stops_identity_rotation(self):
        for n in range(30):                          # 30 senders, 1 wrong guess each
            self.assertIn("Wrong publish password", self.publish(sender(100 + n), "nope"))
        reply = self.publish(sender(999), PW, "Global")
        self.assertIn("Too many wrong publish password", reply)
        self.assertEqual(self.published("Global"), 0)

    def test_review_submission_still_works_while_locked(self):
        for _ in range(5):
            self.publish(sender(1), "nope")
        reply = self.bot.process_message("Local/-/Review me/-/Body/-/", sender(1))
        self.assertNotIn("Too many wrong", reply)
        self.assertEqual(self.count("SELECT COUNT(*) FROM articles WHERE title='Review me' "
                                    "AND status='pending'"), 1)

    def test_limits_are_admin_tunable(self):
        self.m.set_setting("rl_pw_fail_sender_count", "2")
        self.publish(sender(1), "nope")
        self.publish(sender(1), "nope")
        self.assertIn("Too many wrong", self.publish(sender(1), PW))

    def test_failures_logged_for_admin_panel(self):
        for _ in range(6):
            self.publish(sender(1), "nope")
        con = self.m.get_db()
        reasons = [r[0] for r in con.execute("SELECT reason FROM lxmf_submissions ORDER BY id")]
        con.close()
        self.assertEqual(reasons.count("wrong publish password"), 5)
        self.assertEqual(reasons.count("too many wrong publish passwords"), 1)


@unittest.skipUnless(HAVE_LXMF, "rns/lxmf not installed")
class MirrorExportLockoutTests(SandboxCase):

    def setUp(self):
        super().setUp()
        self.bot = self.load_bot()
        self.m.set_mirror_export_password(PW)
        self.m.set_mirror_export_enabled(True)

    def export(self, snd_hex, pw):
        return self.bot.handle_mirror_export_request(pw, snd_hex)

    def test_correct_password_exports(self):
        self.assertTrue(self.export("1" * 32, PW).startswith(self.bot.MIRROR_DATA_PREFIX))

    def test_wrong_guesses_lock_sender(self):
        for _ in range(5):
            self.assertEqual(self.export("1" * 32, "nope"), "Incorrect mirror export password.")
        self.assertIn("Too many wrong mirror export passwords", self.export("1" * 32, PW))
        self.assertTrue(self.export("2" * 32, PW).startswith(self.bot.MIRROR_DATA_PREFIX))

    def test_wrong_guesses_count_toward_request_limit(self):
        self.m.set_setting("rl_pw_fail_sender_count", "100")   # isolate the request limit
        for _ in range(10):
            self.export("1" * 32, "nope")
        self.assertIn("Too many mirror export requests", self.export("1" * 32, PW))

    def test_global_lock(self):
        for n in range(30):
            self.export(f"{n + 100:032x}", "nope")
        self.assertIn("Too many wrong mirror export passwords", self.export("f" * 32, PW))

    def test_publish_and_mirror_buckets_are_separate(self):
        self.m.set_lxmf_publish_password("pub")
        for _ in range(5):
            self.export("1" * 32, "nope")
        reply = self.bot.process_message("pub/-/Local/-/Sep/-/Body/-/", bytes.fromhex("1" * 32))
        self.assertNotIn("Too many", reply)

    def test_disabled_export_still_silent(self):
        self.m.set_mirror_export_enabled(False)
        self.assertIsNone(self.export("1" * 32, "nope"))


class LimitsPageTests(SandboxCase):

    def test_new_fields_render_and_save(self):
        tok = self.s["tok_admin"]
        rc, out, err = harness.run_page(self.app, "admin/limits.mu", {"var_session": tok})
        self.assertEqual(rc, 0, err)
        self.assertIn("Wrong LXMF Passwords", out)
        self.assertIn("rl_pw_fail_global_count`30>", out)
        env = {"var_session": tok, "var_action": "save"}
        for key, val in self.m.LIMIT_DEFAULTS.items():
            env[f"field_{key}"] = str(val)
        env["field_rl_pw_fail_sender_count"] = "7"
        rc, out, err = harness.run_page(self.app, "admin/limits.mu", env)
        self.assertEqual(rc, 0, err)
        self.assertIn("Limits saved.", out)
        self.assertEqual(self.m.get_limit("rl_pw_fail_sender_count"), 7)


if __name__ == "__main__":
    unittest.main(verbosity=2)
