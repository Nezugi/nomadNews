#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.require_login(token)

m.print_header()
print(m.nav_bar(user, token))

publish_cats = [c for c in m.get_categories() if m.can_publish(user, c["id"])]
approve_cats = [c for c in m.get_categories() if m.can_approve_editors(user, c["id"])]

if not publish_cats and not approve_cats:
    print()
    m.error("You don't have review rights in any category.")
    m.print_footer()
    sys.exit()

action = os.environ.get("var_action", "")

# Publish/reject only act on articles that are actually waiting for review.
# Without the status check, can_publish alone was enough to take a live
# article offline via action=reject (a withdraw without can_delete), to
# re-publish a withdrawn or rejected one past the admin-only archive
# "restore" path, or to bump an already-published article back to the top
# (publish_article resets published_at). Re-sends of an old link after
# another reviewer handled the article now get a notice instead.
if action in ("publish", "reject"):
    aid = m.safe_int(os.environ.get("var_id", "0"))
    art = m.get_article(aid)
    if art and m.can_publish(user, art["category_id"]):
        if art["status"] != "pending":
            m.error("This article isn't waiting for review anymore — nothing was changed.")
        elif action == "publish":
            m.publish_article(aid, user["id"])
            m.success("Article published.")
        else:
            reason = os.environ.get("field_reason", "").strip()
            m.reject_article(aid, user["id"], reason)
            m.success("Article rejected.")

if action == "approve_editor":
    app_id = m.safe_int(os.environ.get("var_app", "0"))
    app = m.get_application(app_id)
    if app and m.can_approve_editors(user, app["category_id"]):
        m.approve_application(app_id, user["id"])
        m.success("Editor application approved.")

if action == "reject_editor":
    app_id = m.safe_int(os.environ.get("var_app", "0"))
    app = m.get_application(app_id)
    if app and m.can_approve_editors(user, app["category_id"]):
        m.reject_application(app_id, user["id"])
        m.success("Editor application rejected.")

print()
print(">>Pending Articles")
found_article = False
for cat in publish_cats:
    pending = m.get_pending_articles(category_id=cat["id"])
    for art in pending:
        found_article = True
        print()
        print(f"{m.category_badge(cat)}  `!{m.mu(art['title'])}`!  by {m.mu(m.author_display(art))}")
        print(f"`[View`{m.page_path}/article.mu`id={art['id']}|preview=1|session={token}]  "
              f"`[Publish`{m.page_path}/review_queue.mu`action=publish|id={art['id']}|session={token}]")
        print("Rejection reason (if rejecting):")
        print("`B333`<40|reason`>`b")
        print(f"`[Reject`{m.page_path}/review_queue.mu`*|action=reject|id={art['id']}|session={token}]")
if not found_article:
    print("`F777Nothing pending.`f")

print()
print(">>Pending Editor Applications")
found_app = False
for cat in approve_cats:
    apps = m.get_applications(category_id=cat["id"])
    for app in apps:
        found_app = True
        applicant = m.get_user_by_id(app["user_id"])
        print()
        print(f"{m.category_badge(cat)}  `!{m.mu(applicant['username']) if applicant else '?'}`!")
        if app["message"]:
            print("`F777" + m.mu_block(app["message"]).replace("\n", "`f\n`F777") + "`f")
        print(f"`[Approve`{m.page_path}/review_queue.mu`action=approve_editor|app={app['id']}|session={token}]  "
              f"`[Reject`{m.page_path}/review_queue.mu`action=reject_editor|app={app['id']}|session={token}]")
if not found_app:
    print("`F777No pending applications.`f")

m.print_footer()
