#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token   = os.environ.get("var_session", "")
user    = m.get_session_user(token)
preview = os.environ.get("var_preview", "") == "1"

aid_s = os.environ.get("var_id", "")
aid   = int(aid_s) if aid_s.isdigit() else 0
art   = m.get_article(aid) if aid else None

m.print_header()
print(m.nav_bar(user, token))

if not art:
    print()
    m.error("Article not found.")
    m.print_footer()
    sys.exit()

cat = m.get_category(art["category_id"])

if not m.can_see_category(user, cat):
    print()
    m.error("You don't have access to this category.")
    m.print_footer()
    sys.exit()

is_reviewer = user and m.can_publish(user, cat["id"])
is_owner    = user and art["submitted_by"] == user["id"]

if art["status"] != "published" and not (preview and (is_reviewer or is_owner)):
    print()
    m.error("This article is not available.")
    m.print_footer()
    sys.exit()

can_toggle_breaking = user and art["status"] == "published" and m.can_breaking_news(user, cat["id"])
breaking_notice = ""
if os.environ.get("var_action", "") == "toggle_breaking" and can_toggle_breaking:
    if art["is_breaking"]:
        m.unset_breaking_news(aid)
        breaking_notice = "Removed from Breaking News."
    else:
        headline = os.environ.get("field_breaking_headline", "").strip()
        m.set_breaking_news(aid, user["id"], headline)
        breaking_notice = "Marked as Breaking News."
    art = m.get_article(aid)

if art["status"] == "published":
    # Sitewide load guard: applies to every viewer regardless of who they
    # are, since per-viewer limits alone can't stop many cheaply-generated
    # identities from collectively overwhelming the server.
    if not m.sitewide_view_rate_ok():
        print()
        m.error("This site is experiencing high load right now. Please try again in a moment.")
        m.print_footer()
        sys.exit()
    m.record_sitewide_view()

    remote_id = m.get_remote_identity()
    if m.is_valid_identity(remote_id):
        viewer_key = remote_id
    elif user:
        viewer_key = f"u{user['id']}"
    else:
        viewer_key = "anon"

    if m.view_rate_ok(viewer_key):
        m.record_view_action(viewer_key)
        m.record_view(aid, viewer_key)
    art = m.get_article(aid)

print()
if art["status"] != "published":
    print(f"`Fca4[PREVIEW — status: {art['status']}]`f")
    print()
if breaking_notice:
    m.success(breaking_notice)
    print()

print(f"{m.category_badge(cat)}")
print(f">>`!{m.mu(art['title'])}`!")
if art["is_breaking"]:
    print(m.breaking_badge())
print()
if art["author_mode"] == "self":
    submitter = m.get_user_by_id(art["submitted_by"])
    byline = m.profile_link(m.author_display(art), submitter["id"], token) if submitter else m.mu(m.author_display(art))
else:
    byline = m.mu(art["author_name"])
print(f"`F777By `f{byline}`F777  ·  {m.fmt_time(art['published_at'] or art['created_at'])}  ·  {art['views']} views`f")
if art["edited_at"]:
    editor = m.get_user_by_id(art["edited_by"]) if art["edited_by"] else None
    editor_name = (editor["editor_title"] or editor["username"]) if editor else "an editor"
    print(f"`F555Last edited {m.fmt_time(art['edited_at'])} by {m.mu(editor_name)}`f")
print()

for line in m.mu_lines(art["body"]):
    print(line)
print()

tags = m.get_article_tags(aid)
if tags:
    print(" ".join(f"`[#{m.mu_label(t['name'])}`{m.page_path}/tag.mu`id={t['id']}|session={token}]" for t in tags))
    print()

if art["sources"]:
    print(">>Sources")
    for line in m.mu_lines(art["sources"]):
        if line.strip():
            print(f"`F777{line}`f")
    print()

can_edit = user and ((is_owner and m.can_edit_own(user, cat["id"])) or m.can_edit_others(user, cat["id"]))
if can_edit:
    print(f"`[Edit`{m.page_path}/edit_article.mu`id={aid}|session={token}]  ", end="")

print(f"`[Share`{m.page_path}/share.mu`id={aid}|session={token}]")
print()

# ─── Breaking News ────────────────────────────────────────────────────────────
if can_toggle_breaking:
    if art["is_breaking"]:
        print(f"`[Remove from Breaking News`{m.page_path}/article.mu`id={aid}|action=toggle_breaking|session={token}]")
    else:
        print(">>Mark as Breaking News")
        print("Short headline (shown on the homepage):")
        print("`B333`<50|breaking_headline`>`b")
        print(f"`[Mark as Breaking News`{m.page_path}/article.mu`*|id={aid}|action=toggle_breaking|session={token}]")
    print()

# ─── Save to list ─────────────────────────────────────────────────────────────
if user and m.can_create_list(user):
    list_action = os.environ.get("var_action", "")
    if list_action == "add_to_list":
        lid = m.safe_int(os.environ.get("var_lid", "0"))
        target_list = m.get_list(lid)
        if target_list and target_list["user_id"] == user["id"]:
            m.add_to_list(lid, aid)
            m.success(f"Added to {target_list['name']}.")

    user_lists = m.get_user_lists(user["id"])
    print(">>Save to List")
    if not user_lists:
        print(f"`F777No lists yet.`f  `[Create one`{m.page_path}/my_lists.mu`session={token}]")
    else:
        for lst in user_lists:
            if m.is_in_list(lst["id"], aid):
                print(f"`F1a6✓ {m.mu(lst['name'])}`f")
            else:
                print(f"`[+ {m.mu_label(lst['name'])}`{m.page_path}/article.mu`id={aid}|action=add_to_list|lid={lst['id']}|session={token}]")
    print()

# ─── Comments ─────────────────────────────────────────────────────────────────
# All comment/vote actions are disabled on a mirror, regardless of who's
# logged in (even the admin): a mirror's comments table gets fully
# replaced on every sync, so anything created locally would just silently
# vanish at the next sync — this blocks it server-side, not just in the UI.
mirror_active = m.mirror_is_enabled()
action = os.environ.get("var_action", "")
posted_comment = False

rate_limited = ""

if action == "vote" and user and m.can_vote(user) and not mirror_active:
    if not m.vote_rate_ok(user["id"]):
        rate_limited = "You're voting too fast. Please slow down."
    elif m.votes_at_capacity():
        rate_limited = "Voting is temporarily disabled — the site has reached its configured vote limit."
    else:
        cid = m.safe_int(os.environ.get("var_cid", "0"))
        value = m.safe_int(os.environ.get("var_value", "0"))
        target = m.get_comment(cid)
        # The comment must belong to THIS article (whose category access was
        # checked above) — otherwise any cid could be voted on through any
        # visible article, incl. comments in restricted categories. Deleted
        # comments show no vote links, so they can't be voted on either.
        if (value in (1, -1) and target and target["article_id"] == aid
                and not target["is_deleted"]):
            m.vote_comment(cid, user["id"], value)
            m.record_vote_action(user["id"])

if action == "delete_comment" and user and not mirror_active:
    cid = m.safe_int(os.environ.get("var_cid", "0"))
    target = m.get_comment(cid)
    # Moderation rights are checked against THIS article's category, so the
    # comment must belong to this article — before, a moderator of one
    # category could delete comments anywhere by pairing an article id from
    # their own category with any comment id.
    if target and target["article_id"] == aid and (
            target["user_id"] == user["id"] or m.can_moderate_comments(user, cat["id"])):
        m.delete_comment(cid)

if action == "comment" and user and m.can_comment(user) and not mirror_active:
    if not m.comment_rate_ok(user["id"]):
        rate_limited = "You're commenting too fast. Please wait a bit before posting again."
    elif m.comments_at_capacity():
        rate_limited = "Commenting is temporarily disabled — the site has reached its configured comment limit."
    else:
        body = os.environ.get("field_body", "").strip()
        parent_raw = os.environ.get("var_reply", "")
        parent_id = int(parent_raw) if parent_raw.isdigit() else None
        if parent_id is not None:
            # A reply to a comment of another article would be stored but
            # never shown (it hangs off a parent that isn't in this thread);
            # post it as a top-level comment instead.
            parent = m.get_comment(parent_id)
            if not parent or parent["article_id"] != aid:
                parent_id = None
        if body:
            m.create_comment(aid, parent_id, user["id"], body)
            m.record_comment_action(user["id"])
            posted_comment = True

if rate_limited:
    m.error(rate_limited)

reply_raw = os.environ.get("var_reply", "")
reply_id = int(reply_raw) if reply_raw.isdigit() and not posted_comment else None

print(">>Comments")
print()

all_comments = m.get_comments_for_article(aid)
by_id = {c["id"]: c for c in all_comments}
children = {}
for c in all_comments:
    children.setdefault(c["parent_id"], []).append(c["id"])


# Replies are indented with Micron section depth (a line of only ">"
# characters), never with leading spaces: some clients swallow a Micron
# command that follows leading whitespace, which broke the bold author name
# and the vote links of every nested reply. The comments section itself sits
# at depth 2 (">>Comments"); visual nesting is capped so deep threads stay
# readable on narrow terminals.
COMMENT_BASE_DEPTH = 2
COMMENT_MAX_INDENT = 6


def render_comment(cid, depth):
    """Prints ONE comment; render_thread() walks the tree."""
    c = by_id[cid]
    print(">" * (COMMENT_BASE_DEPTH + min(depth, COMMENT_MAX_INDENT)))
    if c["is_deleted"]:
        print(f"`F777[deleted]`f")
        print()
    else:
        aname = m.comment_author_display(c)
        score = m.get_comment_score(cid)
        print(f"`!{m.mu(aname)}`!  `F777{m.fmt_time(c['created_at'])}`f")
        for line in m.mu_lines(c["body"]):
            print(f"{line}")
        if user and m.can_vote(user) and not mirror_active:
            my_vote = m.get_user_vote(cid, user["id"])
            # Color wraps the whole link from *outside* its `[label`url]
            # brackets, never inside the label itself — a color escape nested
            # inside a link label isn't reliably interpreted by every real
            # client (some show the raw color code as literal text instead
            # of applying it), the same class of bug already hit with
            # checkboxes elsewhere in this suite.
            up_link = f"`[▲`{m.page_path}/article.mu`id={aid}|action=vote|cid={cid}|value=1|session={token}]"
            down_link = f"`[▼`{m.page_path}/article.mu`id={aid}|action=vote|cid={cid}|value=-1|session={token}]"
            if my_vote == 1:
                up_link = f"`F1a6{up_link}`f"
            if my_vote == -1:
                down_link = f"`Ff55{down_link}`f"
            print(f"{up_link}  {score}  {down_link}", end="")
        else:
            print(f"score: {score}", end="")
        if user and m.can_comment(user) and not mirror_active:
            print(f"  `[Reply`{m.page_path}/article.mu`id={aid}|reply={cid}|session={token}]", end="")
        if user and not mirror_active and (c["user_id"] == user["id"] or m.can_moderate_comments(user, cat["id"])):
            print(f"  `[Delete`{m.page_path}/article.mu`id={aid}|action=delete_comment|cid={cid}|session={token}]", end="")
        print()
        print()


def render_thread(root_ids):
    """Depth-first, same order as before, but with an explicit stack instead
    of recursion: a reply chain ~1000 levels deep (5 replies a minute is
    enough to build one in a few hours) hit Python's recursion limit and
    made the article page crash for everyone."""
    stack = [(cid, 0) for cid in reversed(root_ids)]
    seen = set()
    while stack:
        cid, depth = stack.pop()
        if cid in seen:
            continue
        seen.add(cid)
        render_comment(cid, depth)
        for child_id in reversed(children.get(cid, [])):
            stack.append((child_id, depth + 1))


top_level = children.get(None, [])
if not top_level:
    print("`F777No comments yet.`f")
    print()
render_thread(top_level)
if top_level:
    print(">" * COMMENT_BASE_DEPTH)   # back to the comments section's own depth

if mirror_active:
    print("`F777This is a read-only mirror — commenting is disabled here.`f")
elif reply_id and reply_id in by_id:
    print(">>Reply")
    print(f"`[Cancel`{m.page_path}/article.mu`id={aid}|session={token}]")
elif not user:
    print("`F777Log in to comment.`f")
elif not m.can_comment(user):
    print("`F777You don't have permission to comment.`f")
else:
    print(">>Post a Comment")

if user and m.can_comment(user) and not mirror_active:
    print("`B333`<60|body`>`b")
    if reply_id and reply_id in by_id:
        print(f"`[Submit Reply`{m.page_path}/article.mu`*|id={aid}|action=comment|reply={reply_id}|session={token}]")
    else:
        print(f"`[Post Comment`{m.page_path}/article.mu`*|id={aid}|action=comment|session={token}]")
print()

m.print_footer()
