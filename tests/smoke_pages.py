#!/usr/bin/env python3
"""Render every .mu page as anonymous / user / editor / outsider / admin,
with the read-only parameter combinations each page understands. Fails on
any non-zero exit or Python traceback. With --snapshot FILE, also writes a
normalized copy of every page's output so two runs (before/after a change)
can be diffed to spot unintended rendering changes.

Run: python3 tests/smoke_pages.py [--snapshot out.json]
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
import seed     # noqa: E402


def page_params(s):
    """Per-page extra parameter sets (each dict = one request)."""
    return {
        "article.mu": [{"var_id": str(s["a_pub"])}, {"var_id": str(s["a_secret"])},
                       {"var_id": str(s["a_pending"]), "var_preview": "1"},
                       {"var_id": str(s["a_sched"]), "var_preview": "1"},
                       {"var_id": str(s["a_pub"]), "var_reply": str(s["c1"])},
                       {"var_id": "999999"}, {"var_id": "abc"}],
        "share.mu": [{"var_id": str(s["a_pub"])}, {"var_id": str(s["a_pub"]), "var_mode": "full"},
                     {"var_id": str(s["a_secret"])}],
        "edit_article.mu": [{"var_id": str(s["a_pub"])}, {"var_id": str(s["a_pending"])}],
        "category.mu": [{"var_id": str(s["pub_cat"])}, {"var_id": str(s["secret_cat"])},
                        {"var_id": str(s["pub_cat"]), "var_page": "2"}],
        "profile.mu": [{"var_uid": str(s["editor_uid"])}, {"var_uid": str(s["user_uid"])}],
        "list.mu": [{"var_id": str(s["lid"])}],
        "tag.mu": [{"var_id": "1"}, {"var_id": "4"}],
        "search.mu": [{"field_query": "news"}, {"field_query": "secret"}],
        "write_article.mu": [{"var_category": str(s["pub_cat"])},
                             {"var_category": str(s["pub_cat"]), "var_author": "self"}],
        "submit_article.mu": [{"var_category": str(s["pub_cat"])}],
        "apply_editor.mu": [{"var_category": str(s["pub_cat"])}],
        "admin/categories.mu": [{"var_cid": str(s["pub_cat"])}, {"var_action": "pick_color"}],
        "admin/permissions.mu": [{"var_uid": str(s["editor_uid"])},
                                 {"var_uid": str(s["editor_uid"]), "var_cid": str(s["pub_cat"])}],
        "admin/groups.mu": [{"var_gid": str(s["gid"])}],
    }


ROLES = ["anon", "user", "editor", "outsider", "admin"]


def normalize(text, tokens, sandbox_root=None):
    if sandbox_root:
        text = text.replace(sandbox_root, "<SANDBOX>")
    for t in tokens:
        text = text.replace(t, "<TOKEN>")
    text = re.sub(r"\d{2}-\d{2}-\d{4} \d{2}:\d{2}", "<TIME>", text)
    text = re.sub(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?", "<TIME>", text)
    text = re.sub(r"nomadnews_backup_[0-9a-zA-Z_]+\.json", "<BACKUPFILE>", text)
    return text


def main():
    snapshot_path = None
    if "--snapshot" in sys.argv:
        snapshot_path = sys.argv[sys.argv.index("--snapshot") + 1]
    app = harness.make_sandbox()
    try:
        m = harness.load_main(app)
        s = seed.seed(m)
        role_env = {
            "anon": {},
            "user": {"var_session": s["tok_user"], "remote_identity": seed.USER_ID},
            "editor": {"var_session": s["tok_editor"], "remote_identity": seed.EDITOR_ID},
            "outsider": {"var_session": s["tok_outsider"], "remote_identity": seed.OUTSIDER_ID},
            "admin": {"var_session": s["tok_admin"], "remote_identity": seed.ADMIN_ID},
        }
        tokens = [s[k] for k in s if k.startswith("tok_")]
        params = page_params(s)
        pages = sorted(os.path.relpath(p, app) for p in
                       glob.glob(os.path.join(app, "*.mu")) + glob.glob(os.path.join(app, "admin", "*.mu")))
        # logout.mu deletes the session — run it last so it can't break the rest.
        pages.sort(key=lambda p: p == "logout.mu")
        failures, snap, runs = [], {}, 0
        for page in pages:
            for extra in [{}] + params.get(page, []):
                for role in ROLES:
                    env = dict(role_env[role])
                    env.update(extra)
                    rc, out, err = harness.run_page(app, page, env)
                    runs += 1
                    key = f"{page} {role} {json.dumps(extra, sort_keys=True)}"
                    if rc != 0 or "Traceback" in err:
                        failures.append((key, rc, err.strip()[-800:]))
                    snap[key] = normalize(out, tokens, os.path.dirname(app))
        if snapshot_path:
            with open(snapshot_path, "w", encoding="utf-8") as f:
                json.dump(snap, f, indent=1, sort_keys=True)
        print(f"{runs} page renders, {len(failures)} failures")
        for key, rc, err in failures:
            print(f"--- FAIL {key} (rc={rc})\n{err}")
        return 1 if failures else 0
    finally:
        harness.cleanup_sandbox(app)


if __name__ == "__main__":
    sys.exit(main())
