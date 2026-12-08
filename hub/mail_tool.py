"""mail_tool.py - your own mailbox as a tool for the heads: read, search and draft. Optional, off by default.

Works with any mail server that speaks IMAP + SMTP: your own, or a hosted one (most take an app password). It uses
the same [mail] settings as the stage's Mail tab, plus one switch:

    [mail]
    heads = true        # let heads read, search and draft (default false)

A head can NEVER send by itself, whatever its permission mode. `draft` stores the message and puts a card in the
owner's Telegram chat with Send / Discard buttons; the gateway sends it only when an allowed person taps Send
(mail_outbox.on_button). Drafts expire after a day. Every call is one line in the hub audit log (never bodies).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "harness", "stage"))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "harness"))
import audit  # noqa: E402
import mail  # noqa: E402
import mail_outbox  # noqa: E402

SEARCH_MAX = 50


class MailToolError(Exception):
    pass


def settings():
    s = mail.settings()
    if not mail.enabled(s):
        raise MailToolError("mail is not set up: add [mail] to the config (see docs/integrations.md)")
    if not s.get("heads"):
        raise MailToolError("mail is off for heads: set heads = true under [mail] to allow it")
    return s


def _run(action, fn, **meta):
    try:
        out = fn()
    except mail.MailError as e:
        audit.record("mail", action, "error", why=e.detail, **meta)
        raise MailToolError(e.detail)
    except OSError as e:
        audit.record("mail", action, "error", why=type(e).__name__, **meta)
        raise MailToolError(f"mail server: {type(e).__name__}: {e}")
    audit.record("mail", action, "ok", **meta)
    return out


def list_(folder="INBOX", n=20, connect=mail.imap_connect):
    s = settings()
    return _run("list", lambda: mail.list_messages(s, folder, n, connect=connect), folder=folder)


def read(uid, folder="INBOX", connect=mail.imap_connect):
    s = settings()
    return _run("read", lambda: mail.read_message(s, uid, folder, connect=connect), msg=str(uid), folder=folder)


def search(query, folder="INBOX", n=20, connect=mail.imap_connect):
    s = settings()
    if not query or not query.strip():
        raise MailToolError("search needs words to look for")
    return _run("search", lambda: mail.search_messages(s, query, folder, min(int(n), SEARCH_MAX), connect=connect),
                folder=folder)


def draft(to, subject, body, cc="", in_reply_to="", post=None):
    """Store the message and ask the owner. -> {"draft": id, ...}. The head cannot send it."""
    s = settings()
    try:
        mail.build(s, to, subject, body, cc, in_reply_to)          # same checks as sending, before asking anyone
    except mail.MailError as e:
        audit.record("mail", "draft", "refused", why=e.detail)
        raise MailToolError(e.detail)
    d = mail_outbox.add(to, subject, body, cc, in_reply_to, who=audit.identity())
    try:
        mail_outbox.ask_owner(d, post=post)
    except Exception as e:  # noqa: BLE001 - the draft must not sit unseen: say so and remove it
        mail_outbox.drop(d["id"])
        audit.record("mail", "draft", "error", why=f"could not reach the owner: {type(e).__name__}", draft=d["id"])
        raise MailToolError(f"could not put the draft in front of the owner ({type(e).__name__}); nothing was saved")
    audit.record("mail", "draft", "ok", draft=d["id"], to=to)
    return {"draft": d["id"], "status": "waiting for the owner",
            "note": "The owner got Send / Discard buttons in Telegram. You cannot send it yourself."}
