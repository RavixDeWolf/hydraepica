"""login_cmd.py - the Telegram side of /auth. Called from head_lane.handle() before any head sees the message.

/auth from the owner in their DM -> starts login_renew.py (detached, so it survives a gateway or head restart), sends
them the sign-in link, and reports done/failed. While a login waits for its code, the owner's message that looks like the code is
taken here (never reaches a head, never logged), handed over, and deleted from the chat.
"""
import os
import re
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import login_renew as ca  # noqa: E402

OWNER = ca.config.OWNER_ID
CMD = re.compile(r"^/auth(?:@\w+)?\s*$", re.I)
_watching = threading.Lock()


def _is_owner_dm(m):
    return (m.get("from") or {}).get("id") == OWNER and (m.get("chat") or {}).get("type") == "private"


def _alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, TypeError, ValueError):
        return False


def _running():
    st = ca.read_status()
    return st if st.get("state") in ("starting", "need_code", "finishing") and _alive(st.get("pid")) else None


def link_text(url, mins):
    return ("🔐 Claude login. Tap the link, sign in, then copy the code the page shows and paste it here. "
            f"I'll take it from there (and delete it from the chat). It waits {mins} min.\n\n{url}")


def done_text(st):
    if st.get("state") == "done":
        h = st.get("heads") or {}
        heads = ("" if not h else " Heads that were stuck: " + ", ".join(f"{k} {v}" for k, v in h.items()) + ".")
        return f"✅ Claude login renewed ({st.get('email')}, until {st.get('expires_at')}).{heads}"
    return f"❌ /auth failed at {st.get('step')}: {st.get('why')}. Send /auth to try again."


def _watch(tok, m, reply, popen_at, wait_s):
    """Polls status.json for this run; one message per state change. Never silent: a run that vanishes is said."""
    sent_link = False
    t_end = time.time() + wait_s + 300
    with _watching:
        while time.time() < t_end:
            st = ca.read_status()
            if st.get("at", 0) >= popen_at:
                if st.get("state") == "need_code" and not sent_link:
                    reply(tok, m, link_text(st.get("url"), max(1, int((st.get("expires", 0) - time.time()) // 60))))
                    sent_link = True
                elif st.get("state") in ("done", "failed"):
                    ca.log("tg_reported", state=st.get("state"))
                    return reply(tok, m, done_text(st))
                elif not _alive(st.get("pid")):
                    ca.log("tg_run_vanished", state=st.get("state"))
                    return reply(tok, m, f"❌ /auth stopped without finishing (last step: {st.get('state')}). "
                                         f"See {ca.LOG}; send /auth to try again.")
            time.sleep(2)
        ca.log("tg_watch_timeout")
        reply(tok, m, "❌ /auth took too long and I stopped watching it. Send /auth to try again.")


def handle(m, tok, reply, api, spawn=None, wait_s=ca.CODE_WAIT_S):
    """-> True when the message was /auth or the pending code (consumed), else False."""
    if not _is_owner_dm(m):
        return False
    text = (m.get("text") or "").strip()
    if CMD.match(text):
        st = _running()
        if st:
            if st.get("state") == "need_code":
                reply(tok, m, link_text(st.get("url"), max(1, int((st.get("expires", 0) - time.time()) // 60))))
            else:
                reply(tok, m, "A login is already running; I'll tell you when it's done.")
            return True
        t0 = time.time()
        os.makedirs(ca.STATE_DIR, exist_ok=True)
        logf = open(os.path.join(ca.STATE_DIR, "run.out"), "a")
        (spawn or subprocess.Popen)([sys.executable, "-B", os.path.join(HERE, "login_renew.py")],
                                    stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)
        ca.log("tg_start")
        threading.Thread(target=_watch, args=(tok, m, reply, t0 - 1, wait_s), daemon=True).start()
        return True
    if ca.read_status().get("state") == "need_code" and ca.looks_like_code(text):
        ok, why = ca.put_code(text)
        try:
            api(tok, "deleteMessage", chat_id=m["chat"]["id"], message_id=m["message_id"])
        except Exception as e:                    # the code is single-use; say so rather than hide it
            ca.log("tg_delete_failed", err=f"{type(e).__name__}")
            reply(tok, m, "I couldn't delete your code message; it's single-use, but delete it yourself to be tidy.")
        reply(tok, m, "Got the code, finishing the login…" if ok else f"⚠️ {why}")
        return True
    return False
