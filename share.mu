#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import main as m

print("#!c=0")
token = os.environ.get("var_session", "")
user  = m.get_session_user(token)

aid_s = os.environ.get("var_id", "")
aid   = int(aid_s) if aid_s.isdigit() else 0
art   = m.get_article(aid) if aid else None

m.print_header()
print(m.nav_bar(user, token))

if not art or art["status"] != "published":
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

mode = os.environ.get("var_mode", "link")
# The path contains Micron's control character (backtick) and a leading ':',
# which the parser reads as formatting/anchor syntax rather than literal text
# when displayed as plain copyable text (as opposed to inside a `[label`url]
# link) — escape it so this page renders the reference correctly.
article_url = m.escape_micron(f"{m.page_path}/article.mu`id={aid}")

print()
print(f">>Share: {art['title']}")
print()

print(f"`[Link only`{m.page_path}/share.mu`id={aid}|mode=link|session={token}]  "
      f"`[Full text`{m.page_path}/share.mu`id={aid}|mode=full|session={token}]")
print()

print(">>Text to copy into your message")
print("`B333")
if mode == "full":
    print(f"{art['title']}")
    print()
    if art["teaser"]:
        print(art["teaser"])
        print()
    print(art["body"])
    if art["sources"]:
        print()
        print("Sources:")
        print(art["sources"])
else:
    print(f"{art['title']}")
    if art["teaser"]:
        print(art["teaser"])
    print(article_url)
print("`b")
print()

lxmf_address = os.environ.get("field_lxmf", "").strip()
print(">>Send via LXMF")
print("`F777Enter the recipient's LXMF address, then use the compose link — paste the")
print("text above into the message yourself.`f")
print("`B333`<32|lxmf`>`b")
print(f"`[Show Compose Link`{m.page_path}/share.mu`*|id={aid}|mode={mode}|session={token}]")

if lxmf_address:
    if m.is_valid_identity(lxmf_address):
        print()
        print(m.lxmf_link(lxmf_address))
    else:
        print()
        m.error("Not a valid LXMF address (expected 32 hex characters).")

print()
m.print_footer()
