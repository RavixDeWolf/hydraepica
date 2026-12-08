"""Mail for heads: read / search / draft through the hub; only a person's tap sends (mail_outbox)."""
import _harness_env  # noqa: F401  throwaway config + state (must be first)
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "hub"))
sys.path.insert(0, os.path.join(ROOT, "harness"))
import pytest  # noqa: E402

import mail_outbox  # noqa: E402
import mail_tool  # noqa: E402
from test_mail import FakeImap, raw  # noqa: E402

mail = mail_tool.mail
S = {"imap_host": "imap.example.com", "smtp_host": "smtp.example.com", "user": "me@example.com",
     "password": "MAIL_PW", "users": [111111111], "heads": True}
OWNER = {"id": 111111111}
CARD_MSG = {"chat": {"id": 111111111}, "message_id": 42}


@pytest.fixture(autouse=True)
def mailbox(monkeypatch):
    s = dict(S)
    monkeypatch.setattr(mail, "settings", lambda: s)
    for f in os.listdir(mail_outbox.DIR) if os.path.isdir(mail_outbox.DIR) else []:
        os.remove(os.path.join(mail_outbox.DIR, f))
    if os.path.exists(mail_outbox.AUDIT):
        os.remove(mail_outbox.AUDIT)
    return s


def _draft(**kw):
    posted = []
    args = dict(to="ann@example.com", subject="Re: invoice", body="Paid today.")
    args.update(kw)
    r = mail_tool.draft(**args, post=lambda method, **k: posted.append((method, k)) or {"ok": True})
    return r, posted


def _tap(action, did, who=OWNER, deliver=None):
    calls = []
    mail_outbox.on_button({"from": who, "message": CARD_MSG}, f"ml:{action}:{did}",
                          lambda method, **k: calls.append((method, k)), deliver=deliver)
    return calls


def _audit():
    return [json.loads(l) for l in open(mail_outbox.AUDIT)]


def test_off_unless_configured_and_switched_on_for_heads(mailbox):
    mailbox["heads"] = False
    with pytest.raises(mail_tool.MailToolError, match="heads = true"):
        mail_tool.list_(connect=lambda s: FakeImap({}))
    mailbox.clear()
    with pytest.raises(mail_tool.MailToolError, match="not set up"):
        mail_tool.list_(connect=lambda s: FakeImap({}))


def test_list_read_and_search():
    f = FakeImap({"3": raw("Invoice"), "7": raw("Lunch?")})
    assert [m["uid"] for m in mail_tool.list_(connect=lambda s: f)] == ["7", "3"]
    assert mail_tool.read("3", connect=lambda s: f)["subject"] == "Invoice"
    mail_tool.search('invoice "march"', connect=lambda s: f)
    q = [c for c in f.calls if c[0] == "search"][-1]
    assert q[1:] == (None, "TEXT", '"invoice \\"march\\""')          # quoted for IMAP, done by the server
    with pytest.raises(mail_tool.MailToolError):
        mail_tool.search("   ", connect=lambda s: f)


def test_draft_asks_the_owner_and_does_not_send():
    r, posted = _draft()
    assert r["status"] == "waiting for the owner" and "cannot send" in r["note"]
    (method, k), = posted
    assert method == "sendMessage" and k["chat_id"] == 111111111
    assert "To: ann@example.com" in k["text"] and "Paid today." in k["text"]
    buttons = [b["callback_data"] for b in k["reply_markup"]["inline_keyboard"][0]]
    assert buttons == [f"ml:send:{r['draft']}", f"ml:drop:{r['draft']}"]
    assert mail_outbox.get(r["draft"])["to"] == "ann@example.com"


def test_bad_draft_is_refused_before_asking_anyone():
    with pytest.raises(mail_tool.MailToolError, match="addresses"):
        _draft(to="not-an-address")
    assert not os.listdir(mail_outbox.DIR) if os.path.isdir(mail_outbox.DIR) else True


def test_draft_that_cannot_reach_the_owner_is_removed_and_said():
    def down(method, **k):
        raise OSError("network down")
    with pytest.raises(mail_tool.MailToolError, match="nothing was saved"):
        mail_tool.draft("ann@example.com", "Hi", "x", post=down)
    assert [f for f in os.listdir(mail_outbox.DIR) if f.endswith(".json")] == []


def test_owner_tap_sends_once():
    r, _ = _draft()
    sent = []
    calls = _tap("send", r["draft"], deliver=lambda s, m: sent.append(m))
    assert len(sent) == 1 and sent[0]["To"] == "ann@example.com" and sent[0]["Subject"] == "Re: invoice"
    assert calls[0][1]["text"].startswith("✅ Sent.")
    again = _tap("send", r["draft"], deliver=lambda s, m: sent.append(m))       # double tap
    assert len(sent) == 1 and "already" in again[0][1]["text"]
    assert [a["ok"] for a in _audit()] == [True, False]


def test_someone_else_cannot_send():
    r, _ = _draft()
    sent = []
    _tap("send", r["draft"], who={"id": 222222222}, deliver=lambda s, m: sent.append(m))
    assert sent == [] and mail_outbox.get(r["draft"]) is not None
    assert _audit()[-1]["ok"] is False


def test_discard_never_sends():
    r, _ = _draft()
    sent = []
    calls = _tap("drop", r["draft"], deliver=lambda s, m: sent.append(m))
    assert sent == [] and calls[0][1]["text"].startswith("🗑 Discarded.")
    assert mail_outbox.get(r["draft"]) is None


def test_failed_send_is_said_and_the_draft_kept_for_another_tap():
    r, _ = _draft()

    def refuse(s, m):
        raise OSError("connection refused")
    calls = _tap("send", r["draft"], deliver=refuse)
    assert calls[0][1]["text"].startswith("❌ Not sent:") and "connection refused" in calls[0][1]["text"]
    assert mail_outbox.get(r["draft"]) is not None
    sent = []
    _tap("send", r["draft"], deliver=lambda s, m: sent.append(m))
    assert len(sent) == 1


def test_old_drafts_expire(monkeypatch):
    r, _ = _draft()
    d = mail_outbox.get(r["draft"])
    d["ts"] -= mail_outbox.TTL_S + 1
    mail_outbox.restore(d)
    sent = []
    calls = _tap("send", r["draft"], deliver=lambda s, m: sent.append(m))
    assert sent == [] and calls[0][1]["text"].startswith("⌛ Expired")


def test_gateway_routes_mail_buttons():
    import gateway
    assert "ml:" in gateway.CB_HANDLERS
