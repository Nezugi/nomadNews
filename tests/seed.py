"""Deterministic demo data shared by the smoke and unit tests."""
from datetime import datetime, timedelta

ADMIN_ID  = "a" * 32
USER_ID   = "b" * 32
EDITOR_ID = "c" * 32
OUTSIDER_ID = "d" * 32   # registered, no rights, not in any group


def seed(m):
    """Populate a fresh sandbox DB. Returns a dict of ids and tokens."""
    out = {}
    admin_uid, _ = m.register_user_identity("admin", ADMIN_ID)
    con = m.get_db()
    con.execute("UPDATE users SET is_admin=1 WHERE id=?", (admin_uid,))
    con.commit()
    con.close()
    user_uid, _ = m.register_user_identity("user1", USER_ID)
    editor_uid, _ = m.register_user_identity("editor", EDITOR_ID)
    outsider_uid, _ = m.register_user_identity("outsider", OUTSIDER_ID)
    for uid in (user_uid, editor_uid, outsider_uid):
        m.set_user_permissions(uid, 1, 1, 1, 1)

    cats = m.get_categories()
    pub_cat = cats[0]["id"]
    other_cat = cats[1]["id"]
    m.create_category("secret", "Secret", "restricted one", "!", "f55", "restricted")
    secret_cat = m.get_category_by_slug("secret")["id"]
    m.create_group("insiders", "")
    gid = m.get_groups()[0]["id"]
    m.set_category_in_group(secret_cat, gid, True)
    m.set_user_in_group(editor_uid, gid, True)
    m.set_cat_perm(editor_uid, pub_cat, 1, 1, 1, 1, 1, 1, 1, 1)
    m.set_cat_perm(editor_uid, secret_cat, 1, 1, 1, 1, 1, 1, 1, 1)

    future = (datetime.utcnow() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S")
    a_pub = m.create_article(pub_cat, "Public news", "teaser", "Body line 1\nline 2", "src",
                             "self", "", editor_uid, None, ["alpha", "beta"], True)
    a_other = m.create_article(other_cat, "Other cat news", "", "Body", "",
                               "other", "Guest Writer", editor_uid, None, [], True)
    a_pending = m.create_article(pub_cat, "Pending one", "", "Body", "",
                                 "self", "", user_uid, None, ["gamma"], False)
    a_rejected = m.create_article(pub_cat, "Rejected one", "", "Body", "",
                                  "self", "", user_uid, None, [], False)
    m.reject_article(a_rejected, editor_uid, "nope")
    a_withdrawn = m.create_article(pub_cat, "Withdrawn one", "", "Body", "",
                                   "self", "", editor_uid, None, [], True)
    m.withdraw_article(a_withdrawn, editor_uid, "outdated")
    a_sched = m.create_article(pub_cat, "Scheduled one", "", "Body", "",
                               "self", "", editor_uid, future, [], True)
    a_secret = m.create_article(secret_cat, "Secret news", "secret teaser", "Secret body", "",
                                "self", "", editor_uid, None, ["hush"], True)
    m.set_breaking_news(a_pub, editor_uid, "Breaking!")
    m.set_pinned(a_pub, future)

    c1 = m.create_comment(a_pub, None, user_uid, "First comment")
    c2 = m.create_comment(a_pub, c1, editor_uid, "A reply")
    c_secret = m.create_comment(a_secret, None, editor_uid, "secret comment")
    m.vote_comment(c1, editor_uid, 1)
    lid = m.create_list(user_uid, "Reading")
    m.add_to_list(lid, a_pub)
    m.create_application(outsider_uid, pub_cat, "let me in")

    out.update(
        admin_uid=admin_uid, user_uid=user_uid, editor_uid=editor_uid, outsider_uid=outsider_uid,
        pub_cat=pub_cat, other_cat=other_cat, secret_cat=secret_cat, gid=gid,
        a_pub=a_pub, a_other=a_other, a_pending=a_pending, a_rejected=a_rejected,
        a_withdrawn=a_withdrawn, a_sched=a_sched, a_secret=a_secret,
        c1=c1, c2=c2, c_secret=c_secret, lid=lid,
        tok_admin=m.create_session(admin_uid), tok_user=m.create_session(user_uid),
        tok_editor=m.create_session(editor_uid), tok_outsider=m.create_session(outsider_uid),
    )
    return out
