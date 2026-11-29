#!/usr/bin/env python3
"""Regression tests for the critical fixes:
  1. lxmf_bot drops messages whose LXMF signature isn't validated
  2. mirror sync / backup import only insert real columns (no SQL injection)
  3. backups: unguessable filenames, no security/connection settings,
     LXMF BACKUP writes no file, restore keeps passwords/wipe state
  4. scheduled articles actually get published

Run: python3 tests/test_critical.py      (stdlib unittest; the LXMF bot
tests need the rns + lxmf packages and are skipped without them)
"""
import json
import os
import sys
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
import seed     # noqa: E402

try:
    import RNS   # noqa: F401
    import LXMF  # noqa: F401
    HAVE_LXMF = True
except ImportError:
    HAVE_LXMF = False


def iso(delta):
    return (datetime.utcnow() + delta).strftime("%Y-%m-%dT%H:%M:%S")


class SandboxCase(unittest.TestCase):
    """Fresh sandbox + seeded DB per test."""

    def setUp(self):
        self.app = harness.make_sandbox()
        self.m = harness.load_main(self.app)
        self.s = seed.seed(self.m)

    def tearDown(self):
        sys.modules.pop("lxmf_bot", None)
        harness.cleanup_sandbox(self.app)

    def count(self, sql, params=()):
        con = self.m.get_db()
        n = con.execute(sql, params).fetchone()[0]
        con.close()
        return n

    def load_bot(self):
        if self.app not in sys.path:
            sys.path.insert(0, self.app)
        sys.modules.pop("lxmf_bot", None)
        import importlib
        bot = importlib.import_module("lxmf_bot")
        self.assertIs(bot.m, self.m)
        return bot


# ─── 2. Column whitelist ────────────────────────────────────────────────────
INJECTION_KEY = ("id) SELECT ?, ? UNION SELECT username||':'||identity_hash, 900+id FROM users --")


class MirrorInsertTests(SandboxCase):

    def test_injection_key_is_ignored(self):
        payload = {"tags": [{"name": "x", INJECTION_KEY: 100}]}
        ok, msg = self.m.apply_mirror_sync_data(payload)
        self.assertTrue(ok, msg)
        con = self.m.get_db()
        names = [r["name"] for r in con.execute("SELECT name FROM tags")]
        con.close()
        self.assertEqual(names, ["x"])  # no user rows copied into tags
        self.assertEqual(self.count("SELECT COUNT(*) FROM users WHERE username='admin'"), 1)

    def test_backup_import_injection_key_is_ignored(self):
        path = os.path.join(self.m.files_path, "evil.json")
        os.makedirs(self.m.files_path, exist_ok=True)
        with open(path, "w") as f:
            json.dump({"tags": [{"name": "x", INJECTION_KEY: 100}]}, f)
        ok, msg = self.m.import_backup("evil.json")
        self.assertTrue(ok, msg)
        self.assertEqual(self.count("SELECT COUNT(*) FROM tags"), 1)

    def test_unknown_columns_from_newer_schema_are_skipped(self):
        payload = self.m.get_mirror_export_data()
        for a in payload["articles"]:
            a["some_future_column"] = "x"
        ok, msg = self.m.apply_mirror_sync_data(payload)
        self.assertTrue(ok, msg)

    def test_bad_shapes_roll_back_and_keep_content(self):
        before = self.count("SELECT COUNT(*) FROM articles")
        for bad in ({"articles": "nope"}, {"articles": [["list", "row"]]},
                    {"tags": [{"name": {"nested": 1}}]}, ["not", "a", "dict"]):
            ok, msg = self.m.apply_mirror_sync_data(bad)
            self.assertFalse(ok, f"{bad!r} should fail")
            self.assertEqual(self.count("SELECT COUNT(*) FROM articles"), before)

    def test_roundtrip_origin_to_mirror(self):
        payload = json.loads(json.dumps(self.m.get_mirror_export_data()))
        ok, msg = self.m.apply_mirror_sync_data(payload)
        self.assertTrue(ok, msg)
        # only public + published articles, re-attributed to mirror user
        self.assertEqual(self.count("SELECT COUNT(*) FROM articles"), 2)
        self.assertEqual(self.count("SELECT COUNT(*) FROM articles WHERE category_id=?",
                                    (self.s["secret_cat"],)), 0)
        mirror_uid = self.m.get_or_create_mirror_content_user()
        self.assertEqual(self.count("SELECT COUNT(*) FROM articles WHERE submitted_by!=?",
                                    (mirror_uid,)), 0)
        self.assertEqual(self.count("SELECT COUNT(*) FROM comments"), 2)
        self.assertEqual(self.count("SELECT COUNT(*) FROM article_tags"), 2)

    def test_mirror_forces_review_fks_null(self):
        payload = self.m.get_mirror_export_data()
        payload["articles"][0]["reviewed_by"] = self.s["admin_uid"]
        payload["articles"][0]["edited_by"] = self.s["admin_uid"]
        ok, _ = self.m.apply_mirror_sync_data(payload)
        self.assertTrue(ok)
        self.assertEqual(self.count(
            "SELECT COUNT(*) FROM articles WHERE reviewed_by IS NOT NULL OR edited_by IS NOT NULL"), 0)


# ─── 3. Backups ─────────────────────────────────────────────────────────────
class BackupTests(SandboxCase):

    def arm_security_settings(self):
        m = self.m
        m.set_wipe_passwords("pw-one-xyz", "pw-two-xyz")
        m.set_wipe_enabled(True)
        m.set_lxmf_publish_password("publish-pw")
        m.set_mirror_export_password("mirror-pw")
        m.set_mirror_export_enabled(True)
        m.set_mirror_config("e" * 32, "origin-pw", 30)
        m.set_setting("lxmf_bot_address", "f" * 32)
        m.set_setting("site_name", "My Node News")

    def test_filename_random_and_not_guessable(self):
        f1, f2 = self.m.export_backup(), self.m.export_backup()
        self.assertNotEqual(f1, f2)
        for f in (f1, f2):
            self.assertRegex(f, r"^nomadnews_backup_\d{8}_\d{6}_[0-9a-f]{32}\.json$")
            self.assertFalse(self.m.backup_filename_is_guessable(f))
        self.assertTrue(self.m.backup_filename_is_guessable("nomadnews_backup_20260101_120000.json"))

    def test_no_security_or_connection_settings_in_backup(self):
        self.arm_security_settings()
        fname = self.m.export_backup()
        with open(os.path.join(self.m.files_path, fname)) as f:
            data = json.load(f)
        keys = {r["key"] for r in data["settings"]}
        self.assertIn("site_name", keys)
        for k in keys:
            self.assertFalse(k.startswith(("wipe_", "mirror_", "lxmf_")), k)
        raw = json.dumps(data)
        for secret in ("e" * 32, "f" * 32, "origin-pw"):
            self.assertNotIn(secret, raw)

    def test_restore_keeps_security_state_and_restores_content(self):
        self.arm_security_settings()
        fname = self.m.export_backup()
        articles_before = self.count("SELECT COUNT(*) FROM articles")
        # change content + a normal setting after the backup
        self.m.create_article(self.s["pub_cat"], "After backup", "", "x", "", "self", "",
                              self.s["editor_uid"], None, [], True)
        self.m.set_setting("site_name", "Changed")
        ok, msg = self.m.import_backup(fname)
        self.assertTrue(ok, msg)
        self.assertEqual(self.count("SELECT COUNT(*) FROM articles"), articles_before)
        self.assertEqual(self.m.get_setting("site_name"), "My Node News")
        self.assertTrue(self.m.wipe_is_enabled())
        self.assertTrue(self.m.verify_wipe_password1("pw-one-xyz"))
        self.assertTrue(self.m.verify_lxmf_publish_password("publish-pw"))
        self.assertTrue(self.m.mirror_export_is_enabled())
        self.assertEqual(self.m.get_setting(self.m.MIRROR_ORIGIN_PW_KEY), "origin-pw")

    def test_crafted_backup_cannot_set_security_settings(self):
        os.makedirs(self.m.files_path, exist_ok=True)
        with open(os.path.join(self.m.files_path, "crafted.json"), "w") as f:
            json.dump({"settings": [{"key": "wipe_enabled", "value": "1"},
                                    {"key": "lxmf_publish_pw_hash", "value": "deadbeef"},
                                    {"key": "site_name", "value": "Crafted"}]}, f)
        ok, msg = self.m.import_backup("crafted.json")
        self.assertTrue(ok, msg)
        self.assertEqual(self.m.get_setting("wipe_enabled", ""), "")
        self.assertEqual(self.m.get_setting("lxmf_publish_pw_hash", ""), "")
        self.assertEqual(self.m.get_setting("site_name"), "Crafted")

    def test_import_rejects_non_object(self):
        os.makedirs(self.m.files_path, exist_ok=True)
        with open(os.path.join(self.m.files_path, "list.json"), "w") as f:
            json.dump([1, 2], f)
        ok, _ = self.m.import_backup("list.json")
        self.assertFalse(ok)
        self.assertGreater(self.count("SELECT COUNT(*) FROM articles"), 0)

    def test_old_backup_format_still_importable(self):
        """A backup produced by the pre-fix code (all settings, old name)."""
        con = self.m.get_db()
        data = {t: [dict(r) for r in con.execute(f"SELECT * FROM {t}")] for t in self.m.BACKUP_TABLES}
        con.close()
        name = "nomadnews_backup_20250101_000000.json"
        os.makedirs(self.m.files_path, exist_ok=True)
        with open(os.path.join(self.m.files_path, name), "w") as f:
            json.dump(data, f)
        ok, msg = self.m.import_backup(name)
        self.assertTrue(ok, msg)

    def test_backup_page_warns_about_old_files(self):
        os.makedirs(self.m.files_path, exist_ok=True)
        open(os.path.join(self.m.files_path, "nomadnews_backup_20250101_000000.json"), "w").write("{}")
        self.m.export_backup()
        rc, out, err = harness.run_page(self.app, "admin/backup.mu",
                                        {"var_session": self.s["tok_admin"]})
        self.assertEqual(rc, 0, err)
        self.assertEqual(out.count("Old backup with a guessable name"), 1)
        rc, out, err = harness.run_page(self.app, "admin/backup.mu",
                                        {"var_session": self.s["tok_admin"], "var_action": "export"})
        self.assertEqual(rc, 0, err)
        self.assertIn("Backup created: nomadnews_backup_", out)

    @unittest.skipUnless(HAVE_LXMF, "rns/lxmf not installed")
    def test_lxmf_backup_writes_no_file(self):
        bot = self.load_bot()
        con = self.m.get_db()
        con.execute("UPDATE users SET lxmf_address=?, lxmf_verified=1 WHERE id=?", ("1" * 32, self.s["admin_uid"]))
        con.commit()
        con.close()
        os.makedirs(self.m.files_path, exist_ok=True)
        before = set(os.listdir(self.m.files_path))
        reply = bot.handle_backup_request("1" * 32)
        self.assertEqual(set(os.listdir(self.m.files_path)), before)
        body = reply.split("\n\n", 1)[1]
        data = json.loads(body)
        self.assertIn("articles", data)


# ─── 4. Scheduled publishing ────────────────────────────────────────────────
class ScheduledTests(SandboxCase):

    def make_due(self, aid, delta=timedelta(minutes=-5)):
        con = self.m.get_db()
        con.execute("UPDATE articles SET publish_at=? WHERE id=?", (iso(delta), aid))
        con.commit()
        con.close()

    def test_due_article_is_promoted(self):
        aid = self.s["a_sched"]
        self.assertEqual(self.m.get_article(aid)["status"], "scheduled")
        self.assertEqual(self.m.promote_due_scheduled_articles(), 0)  # still in the future
        self.make_due(aid)
        self.assertEqual(self.m.promote_due_scheduled_articles(), 1)
        art = self.m.get_article(aid)
        self.assertEqual(art["status"], "published")
        self.assertEqual(art["published_at"], art["publish_at"])
        self.assertIn(aid, [a["id"] for a in self.m.get_articles(category_id=self.s["pub_cat"])])

    def test_only_scheduled_status_is_touched(self):
        for key in ("a_pending", "a_rejected", "a_withdrawn"):
            self.make_due(self.s[key])
        self.m.promote_due_scheduled_articles()
        self.assertEqual(self.m.get_article(self.s["a_pending"])["status"], "pending")
        self.assertEqual(self.m.get_article(self.s["a_rejected"])["status"], "rejected")
        self.assertEqual(self.m.get_article(self.s["a_withdrawn"])["status"], "withdrawn")

    def test_page_request_promotes(self):
        self.make_due(self.s["a_sched"])
        rc, out, err = harness.run_page(self.app, "category.mu", {"var_id": str(self.s["pub_cat"])})
        self.assertEqual(rc, 0, err)
        self.assertIn("Scheduled one", out)
        self.assertEqual(self.m.get_article(self.s["a_sched"])["status"], "published")

    def test_future_article_hidden_from_pages(self):
        rc, out, err = harness.run_page(self.app, "category.mu", {"var_id": str(self.s["pub_cat"])})
        self.assertEqual(rc, 0, err)
        self.assertNotIn("Scheduled one", out)

    @unittest.skipUnless(HAVE_LXMF, "rns/lxmf not installed")
    def test_bot_promotes_before_digest_and_latest(self):
        bot = self.load_bot()
        sent = []
        bot.send_to_address = lambda dest, text: sent.append((dest, text))
        self.m.subscribe_to_category("2" * 32, self.s["pub_cat"])
        self.m.set_digest_last_run_at(iso(timedelta(hours=-1)))
        self.make_due(self.s["a_sched"], timedelta(minutes=-10))
        self.m.set_digest_force_send(True)
        bot.run_digest_if_due()
        self.assertEqual(len(sent), 1)
        self.assertIn("Scheduled one", sent[0][1])
        # LATEST path
        aid2 = self.m.create_article(self.s["pub_cat"], "Second scheduled", "", "x", "", "self", "",
                                     self.s["editor_uid"], iso(timedelta(days=1)), [], True)
        self.make_due(aid2, timedelta(seconds=-1))
        reply = bot.handle_latest("Local", "", "3" * 32)
        self.assertIn("Second scheduled", reply)


# ─── 1. LXMF signature check ────────────────────────────────────────────────
class FakeMessage:
    def __init__(self, sender_hex, content, validated, reason=None):
        self.source_hash = bytes.fromhex(sender_hex)
        self._content = content
        self.signature_validated = validated
        self.unverified_reason = reason

    def content_as_string(self):
        return self._content


@unittest.skipUnless(HAVE_LXMF, "rns/lxmf not installed")
class SignatureTests(SandboxCase):

    def setUp(self):
        super().setUp()
        self.bot = self.load_bot()
        self.processed = []
        self.real_process = self.bot.process_message
        self.paths = []
        import RNS as _RNS
        self._orig_request_path = _RNS.Transport.request_path
        _RNS.Transport.request_path = lambda h: self.paths.append(h)
        while not self.bot.reply_queue.empty():
            self.bot.reply_queue.get()

    def tearDown(self):
        import RNS as _RNS
        _RNS.Transport.request_path = self._orig_request_path
        super().tearDown()

    def queued(self):
        out = []
        while not self.bot.reply_queue.empty():
            out.append(self.bot.reply_queue.get())
        return out

    def test_invalid_signature_dropped(self):
        LX = self.bot.LXMF.LXMessage
        self.bot.lxmf_delivery(FakeMessage("4" * 32, "HELP", False, LX.SIGNATURE_INVALID))
        self.assertEqual(self.queued(), [])
        self.assertEqual(self.paths, [])

    def test_unknown_source_dropped_and_path_requested(self):
        LX = self.bot.LXMF.LXMessage
        self.bot.lxmf_delivery(FakeMessage("4" * 32, "HELP", False, LX.SOURCE_UNKNOWN))
        self.assertEqual(self.queued(), [])
        self.assertEqual(self.paths, [bytes.fromhex("4" * 32)])

    def test_valid_signature_processed(self):
        self.bot.lxmf_delivery(FakeMessage("4" * 32, "HELP", True))
        q = self.queued()
        self.assertEqual(len(q), 1)
        self.assertIn("nomadNews LXMF commands", q[0][1])

    def test_spoofed_mirror_data_does_not_replace_content(self):
        origin = "5" * 32
        self.m.set_mirror_config(origin, "pw", 60)
        self.m.set_mirror_enabled(True)
        before = self.count("SELECT COUNT(*) FROM articles")
        payload = "MIRROR_DATA/-/" + json.dumps({"categories": [], "articles": []})
        LX = self.bot.LXMF.LXMessage
        self.bot.lxmf_delivery(FakeMessage(origin, payload, False, LX.SIGNATURE_INVALID))
        self.assertEqual(self.count("SELECT COUNT(*) FROM articles"), before)
        # the genuine (validated) origin still syncs
        self.bot.lxmf_delivery(FakeMessage(origin, payload, True))
        self.assertEqual(self.count("SELECT COUNT(*) FROM articles"), 0)
        self.assertEqual(self.queued(), [])  # no reply to MIRROR_DATA

    def test_spoofed_sender_cannot_submit_as_user(self):
        addr = "6" * 32
        con = self.m.get_db()
        con.execute("UPDATE users SET lxmf_address=?, lxmf_verified=1 WHERE id=?", (addr, self.s["editor_uid"]))
        con.commit()
        con.close()
        before = self.count("SELECT COUNT(*) FROM articles")
        LX = self.bot.LXMF.LXMessage
        self.bot.lxmf_delivery(FakeMessage(addr, "Local/-/Forged/-/Body/-/", False,
                                           LX.SIGNATURE_INVALID))
        self.assertEqual(self.count("SELECT COUNT(*) FROM articles"), before)
        self.bot.lxmf_delivery(FakeMessage(addr, "Local/-/Real/-/Body/-/", True))
        self.assertEqual(self.count("SELECT COUNT(*) FROM articles WHERE title='Real' AND submitted_by=?",
                                    (self.s["editor_uid"],)), 1)

    def test_real_lxmrouter_marks_forged_signature_invalid(self):
        """Ground truth from the actual LXMF library: a message whose claimed
        source is a known identity but which is signed by a different key
        is still delivered by LXMRouter, with signature_validated False —
        i.e. exactly the case lxmf_delivery() must reject itself."""
        import RNS as _RNS
        import LXMF as _LXMF
        victim = _RNS.Identity()
        attacker = _RNS.Identity()
        bot_id = _RNS.Identity()
        bot_dest = _RNS.Destination(bot_id, _RNS.Destination.OUT, _RNS.Destination.SINGLE, "lxmf", "delivery")
        victim_dest = _RNS.Destination(victim, _RNS.Destination.OUT, _RNS.Destination.SINGLE, "lxmf", "delivery")
        # make the victim's identity "known" to the receiving side
        _RNS.Identity.remember(b"\x00" * 32, victim_dest.hash, victim.get_public_key(), None)
        forged_src = _RNS.Destination(attacker, _RNS.Destination.OUT, _RNS.Destination.SINGLE, "lxmf", "delivery")
        lxm = _LXMF.LXMessage(bot_dest, forged_src, "HELP", "t", desired_method=_LXMF.LXMessage.DIRECT)
        lxm.pack()
        # positive control: the untampered message from a known sender
        # validates, so a False below is due to the forgery, not the setup
        _RNS.Identity.remember(b"\x01" * 32, forged_src.hash, attacker.get_public_key(), None)
        genuine = _LXMF.LXMessage.unpack_from_bytes(lxm.packed)
        self.assertTrue(genuine.signature_validated)
        self.assertTrue(self.bot.message_is_authentic(genuine))
        packed = bytearray(lxm.packed)
        # swap in the victim's source hash (bytes 16..32 of the packed message)
        packed[16:32] = victim_dest.hash
        unpacked = _LXMF.LXMessage.unpack_from_bytes(bytes(packed))
        self.assertEqual(unpacked.source_hash, victim_dest.hash)
        self.assertFalse(unpacked.signature_validated)
        self.assertFalse(self.bot.message_is_authentic(unpacked))


if __name__ == "__main__":
    unittest.main(verbosity=2)
