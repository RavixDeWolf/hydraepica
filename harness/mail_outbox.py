"""mail_outbox.py - mail a head drafted, waiting for the owner's tap. Only a person can send it.

  add()        the hub's mail tool stores a draft (STATE_DIR/mail_outbox/<id>.json)
  ask_owner()  posts it to the owner's chat with Send / Discard buttons ("ml:send:<id>" / "ml:drop:<id>")
  on_button()  the gateway, on a tap: checks the person may use mail, sends (or discards) once, edits the card

A draft is used once: the file is claimed by an atomic rename before anything is sent, so a double tap cannot send
twice. Drafts older than a day expire. Every outcome is a line in STATE_DIR/stage/mail_audit.jsonl (the Mail tab's
audit log), never the body.
"""
import json
import os
import secrets
import sys
import time

import config

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "stage"))
import mail  # noqa: E402

DIR = os.path.join(config.STATE_DIR, "mail_outbox")
AUDIT = os.path.join(config.STATE_DIR, "stage", "mail_audit.jsonl")
TTL_S = 24 * 3600
PREVIEW = 3000
SECRETS = os.path.join(os.path.expanduser("~"), ".config", "harness", "secrets.env")


def _path(did, suffix=".json"):
    if not (did.isalnum() and len(did) <= 32):
        raise ValueError("bad draft id")
    return os.path.join(DIR, did + suffix)


def add(to, subject, body, cc="", in_reply_to="", who="", now=time.time):
    os.makedirs(DIR, mode=0o700, exist_ok=True)
    d = {"id": secrets.token_hex(6), "to": to, "cc": cc, "subject": subject, "body": body,
         "in_reply_to": in_reply_to, "who": who, "ts": now()}
    tmp = _path(d["id"], ".tmp")
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        json.dump(d, f)
    os.replace(tmp, _path(d["id"]))
    return d


def restore(d):
    """Put a claimed draft back (after a failed send), same id, so its Send button works again."""
    os.makedirs(DIR, mode=0o700, exist_ok=True)
    tmp = _path(d["id"], ".tmp")
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump({k: v for k, v in d.items() if k != "expired"}, f)
    os.replace(tmp, _path(d["id"]))


def get(did):
    try:
        return json.load(open(_path(did)))
    except (OSError, ValueError):
        return None


def drop(did):
    try:
        os.remove(_path(did))
        return True
    except OSError:
        return False


def claim(did, now=time.time):
    """Take the draft for sending or discarding: -> the draft, or None if gone, used or expired. Atomic."""
    src, dst = _path(did), _path(did, ".claimed")
    try:
        os.rename(src, dst)
    except OSError:
        return None
    try:
        d = json.load(open(dst))
    finally:
        os.remove(dst)
    if now() - d.get("ts", 0) > TTL_S:
        return {"expired": True, **d}
    return d


def card(d):
    lines = [f"✉️ Draft from {d.get('who') or 'a head'}. Send it?", "", f"To: {d['to']}"]
    if d.get("cc"):
        lines.append(f"Cc: {d['cc']}")
    lines += [f"Subject: {d['subject']}", ""]
    body = d["body"] if len(d["body"]) <= PREVIEW else d["body"][:PREVIEW] + f"\n… ({len(d['body'])} characters)"
    return "\n".join(lines) + body


def _token():
    try:
        return config.bot_token()
    except RuntimeError:
        var = config._tg.get("bot_token_env", "HARNESS_BOT_TOKEN")    # the hub may not share the gateway's env
        try:
            for line in open(SECRETS):
                k, _, v = line.strip().partition("=")
                if k.strip() == var:
                    return v.strip().strip('"').strip("'")
        except OSError:
            pass
        raise


def ask_owner(d, post=None):
    """Put the draft in front of the owner. post(method, **kw) is injectable; default = the Bot API."""
    if post is None:
        import tgapi
        tok = _token()
        post = lambda method, **kw: tgapi._api(tok, method, **kw)  # noqa: E731
    r = post("sendMessage", chat_id=config.CHAT_ID, text=card(d), reply_markup={"inline_keyboard": [[
        {"text": "Send", "callback_data": f"ml:send:{d['id']}"},
        {"text": "Discard", "callback_data": f"ml:drop:{d['id']}"}]]})
    if isinstance(r, dict) and r.get("ok") is False:
        raise RuntimeError(r.get("description", "Telegram refused the message"))
    return r


def on_button(cq, data, api, deliver=None):
    """Gateway callback for "ml:" buttons. api(method, **kw) is the gateway's Bot API call."""
    uid = (cq.get("from") or {}).get("id")
    msg = cq.get("message") or {}
    _, action, did = (data.split(":", 2) + ["", ""])[:3]

    def edit(text):
        try:
            api("editMessageText", chat_id=(msg.get("chat") or {}).get("id"), message_id=msg.get("message_id"),
                text=text)
        except Exception:  # noqa: BLE001 - the audit line below still records what happened
            pass

    def log(outcome, **kw):
        mail.audit(AUDIT, f"tg:{uid}", f"head-draft-{action}", ok=outcome == "ok", draft=did, **kw)

    if action not in ("send", "drop") or not did.isalnum():
        return
    if not mail.allowed(uid or 0):
        log("refused", why="not allowed to use mail")
        return
    d = claim(did)
    if d is None:
        edit("This draft was already sent, discarded or removed.")
        return log("gone")
    head = card(d).split("\n", 1)[1]
    if d.get("expired"):
        edit("⌛ Expired (older than a day), not sent." + head)
        return log("expired")
    if action == "drop":
        edit("🗑 Discarded." + head)
        return log("ok")
    try:
        r = mail.send(mail.settings(), d["to"], d["subject"], d["body"], d.get("cc", ""), d.get("in_reply_to", ""),
                      **({"deliver": deliver} if deliver else {}))
    except Exception as e:  # noqa: BLE001 - told to the owner and logged, never swallowed
        why = getattr(e, "detail", None) or f"{type(e).__name__}: {e}"
        restore(d)
        edit(f"❌ Not sent: {why}\nThe draft is kept: tap Send to try again." + head)
        api_kb = {"inline_keyboard": [[{"text": "Send", "callback_data": f"ml:send:{did}"},
                                       {"text": "Discard", "callback_data": f"ml:drop:{did}"}]]}
        try:
            api("editMessageReplyMarkup", chat_id=(msg.get("chat") or {}).get("id"),
                message_id=msg.get("message_id"), reply_markup=api_kb)
        except Exception:  # noqa: BLE001
            pass
        return log("error", why=str(why)[:200])
    edit("✅ Sent." + head)
    log("ok", message_id=r.get("message_id"))
