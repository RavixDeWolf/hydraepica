#!/usr/bin/env python3
"""login_renew.py - renew this host's Claude Code login from Telegram (/auth).

The host runs `claude auth login`; the bot hands the owner the sign-in link; they sign in on any device; the page
shows a code; they paste it into the chat; the bot hands it to this script, which types it into the waiting CLI,
confirms with `claude auth status`, then restarts and notifies heads that were stuck on the login.
No stored password, no browser automation.

State dir (HARNESS_LOGIN_STATE, default <state_dir>/login):
  status.json  {"state": starting|need_code|finishing|done|failed, ...}  read by the gateway
  code         the pasted code, mode 0600, written by put_code(), deleted the moment it is read
  auth.log     every step (never the code)
  lock         flock: one login at a time
  login_renew.py [--config-dir DIR] [--no-heads]   -> one JSON line; exit 0 logged in, 1 failed, 2 already running
"""
import fcntl
import glob
import json
import os
import re
import socket
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402

STATE_DIR = os.environ.get("HARNESS_LOGIN_STATE", os.path.join(config.STATE_DIR, "login"))
STATUS = os.path.join(STATE_DIR, "status.json")
CODE_FILE = os.path.join(STATE_DIR, "code")
LOG = os.path.join(STATE_DIR, "auth.log")
LOCK = os.path.join(STATE_DIR, "lock")
HEADS_DIR = os.environ.get("HARNESS_LOGIN_HEADS", config.STATE_DIR)
CODE_WAIT_S = int(os.environ.get("HARNESS_LOGIN_CODE_WAIT", "600"))
STUCK = re.compile(r"(authentication_failed|please run /login|invalid api key|oauth token has expired|not logged in)", re.I)
CODE_RE = re.compile(r"[A-Za-z0-9_\-]{20,}#[A-Za-z0-9_\-]{8,}")
NOTE = ("[System note: the owner renewed the Claude login with /auth at {t}. If a turn of yours failed on the "
        "login error, it was interrupted. Reply in one short line that you are back online.]")


def pretty_time(iso):
    """2026-12-22T23:19:49.035Z -> 'Dec 22, 5:19 pm' in the host's local time zone (%Z appended)."""
    import datetime
    try:
        d = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()
        return d.strftime("%b %-d, %-I:%M %p").replace("AM", "am").replace("PM", "pm") + d.strftime(" %Z")
    except (AttributeError, ValueError):
        return iso


def _now_ct():
    return time.strftime("%-I:%M %p", time.localtime())


def log(event, **kw):
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(LOG, "a") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + json.dumps({"event": event, **kw}) + "\n")


def status(state, **kw):
    os.makedirs(STATE_DIR, exist_ok=True)
    d = {"state": state, "pid": os.getpid(), "at": time.time(), **kw}
    tmp = STATUS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f)
    os.replace(tmp, STATUS)
    log("state", state=state, **{k: v for k, v in kw.items() if k != "url"})
    return d


def read_status():
    try:
        with open(STATUS) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


OSC = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")      # terminal hyperlink wrappers (ESC]8;;URL ESC\\)


def find_url(text):
    m = re.search(r"https://claude\.(?:ai|com)/oauth/authorize\?[^\s\x1b\x07]+", OSC.sub("", text or ""))
    return m.group(0) if m else None


def find_code(text):
    """The sign-in page's code is <long token>#<state>. Pasted text may carry spaces/newlines from the phone."""
    m = CODE_RE.search(re.sub(r"\s+", "", text or ""))
    return m.group(0) if m else None


def looks_like_code(text):
    return find_code(text) is not None


def put_code(text):
    """Gateway side. -> (ok, why). Writes the code (0600) for the waiting run; never logs it."""
    code = find_code(text)
    if not code:
        return False, "that doesn't look like the sign-in code (it's long and has a # in it)"
    if read_status().get("state") != "need_code":
        return False, "no login is waiting for a code; send /auth to start one"
    os.makedirs(STATE_DIR, exist_ok=True)
    fd = os.open(CODE_FILE + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(code)
    os.replace(CODE_FILE + ".tmp", CODE_FILE)
    log("code_received", length=len(code))
    return True, "ok"


def take_code(wait_s=CODE_WAIT_S, sleep=time.sleep, now=time.time):
    t0 = now()
    while now() - t0 < wait_s:
        if os.path.exists(CODE_FILE):
            with open(CODE_FILE) as f:
                code = f.read().strip()
            os.unlink(CODE_FILE)
            return code
        sleep(1)
    return None


def auth_status(env):
    r = subprocess.run(["claude", "auth", "status"], capture_output=True, text=True, timeout=60, env=env)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"loggedIn": False, "raw": (r.stdout + r.stderr)[-300:]}


# ---- heads -------------------------------------------------------------------------------------------------------
def _sock_req(sock, req, timeout=10):
    c = socket.socket(socket.AF_UNIX)
    c.settimeout(timeout)
    try:
        c.connect(sock)
        c.sendall((json.dumps(req) + "\n").encode())
        buf = b""
        while b"\n" not in buf:
            chunk = c.recv(65536)
            if not chunk:
                break
            buf += chunk
        return json.loads(buf.split(b"\n")[0] or b"{}")
    finally:
        c.close()


def heads(heads_dir=HEADS_DIR):
    """-> [(lane, socket, unit)]: every head has its own folder under the state dir."""
    out = []
    for s in sorted(glob.glob(os.path.join(heads_dir, "*", "head.sock"))):
        lane = os.path.basename(os.path.dirname(s))
        out.append((lane, s, f"harness-head@{lane}.service"))
    return out


def stuck_heads(req=_sock_req, heads_dir=HEADS_DIR):
    """-> [(lane, sock, unit)] whose screen shows the login error. Asleep or unreachable heads are not stuck."""
    found = []
    for lane, sock, unit in heads(heads_dir):
        try:
            st = req(sock, {"t": "status"})
        except (OSError, ValueError):
            continue
        tail = "\n".join(st.get("tail") or [])
        if st.get("state") == "login_required" or STUCK.search(tail):
            found.append((lane, sock, unit))
    return found


def revive(stuck, req=_sock_req, sh=subprocess.run, sleep=time.sleep):
    """Restart each stuck head (it re-reads the new login on start), then give it the note. -> {lane: result}.
    The main head goes last: restarting it ends any turn that may be watching this."""
    res = {}
    t = _now_ct()
    for lane, sock, unit in sorted(stuck, key=lambda x: x[0] == "main"):
        r = sh(["systemctl", "--user", "restart", unit], capture_output=True, text=True, timeout=60)
        log("head_restart", lane=lane, unit=unit, rc=r.returncode, err=(r.stderr or "")[-200:])
        if r.returncode != 0:
            res[lane] = "restart failed"
            continue
        ok = False
        for _ in range(30):
            sleep(3)
            try:
                if req(sock, {"t": "status"}).get("state") == "idle":
                    ok = True
                    break
            except (OSError, ValueError):
                pass
        if not ok:
            res[lane] = "restarted, not ready in 90 s"
            log("head_not_ready", lane=lane)
            continue
        try:
            a = req(sock, {"t": "send", "text": NOTE.format(t=t)}, timeout=30)
            res[lane] = "back" if a.get("t") == "ack" else "restarted, note failed"
        except (OSError, ValueError) as e:
            res[lane] = f"restarted, note failed ({type(e).__name__})"
        log("head_noted", lane=lane, result=res[lane])
    return res


# ---- the login -----------------------------------------------------------------------------------------------------
def run(config_dir=None, do_heads=True):
    import pexpect
    env = dict(os.environ, BROWSER="/bin/true")
    env.pop("DISPLAY", None)
    if config_dir:
        env["CLAUDE_CONFIG_DIR"] = config_dir
    before = auth_status(env)
    status("starting", config_dir=config_dir)
    cli = pexpect.spawn("claude", ["auth", "login", "--claudeai"], env=env, encoding="utf-8", timeout=60,
                        dimensions=(50, 4000))
    try:
        cli.expect(r"https://claude\.(?:ai|com)/oauth/authorize\?\S+")
        url = find_url(cli.after)
        cli.expect(r"(?i)paste code")
        status("need_code", url=url, expires=time.time() + CODE_WAIT_S)
        code = take_code()
        if not code:
            return status("failed", step="code", why=f"no code within {max(1, CODE_WAIT_S // 60)} min")
        status("finishing")
        cli.sendline(code)
        i = cli.expect([r"(?i)success|logged in", r"(?i)error|invalid|failed", pexpect.EOF], timeout=90)
        tail = (cli.before or "")[-300:] + (cli.after if isinstance(cli.after, str) else "")
        if i == 1:                               # EOF or a success line both go to the real check below
            return status("failed", step="cli", why=re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", tail).strip()[-200:])
    except pexpect.TIMEOUT:
        return status("failed", step="cli", why="claude auth login stopped answering")
    except pexpect.EOF:
        return status("failed", step="cli", why="claude auth login exited: " + (cli.before or "")[-200:])
    finally:
        if cli.isalive():
            cli.terminate(force=True)
    after = auth_status(env)
    if not after.get("loggedIn"):
        return status("failed", step="verify", why="claude auth status says not logged in")
    fixed = {}
    if do_heads and not config_dir:
        fixed = revive(stuck_heads())
    return status("done", email=after.get("email"), plan=after.get("subscriptionType"),
                  expires_at=pretty_time(after.get("loginExpiresAt")), expires_iso=after.get("loginExpiresAt"), was=before.get("loginExpiresAt"), heads=fixed)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    cfg = argv[argv.index("--config-dir") + 1] if "--config-dir" in argv else None
    os.makedirs(STATE_DIR, exist_ok=True)
    lk = open(LOCK, "w")
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print(json.dumps({"state": "busy", "why": "a login is already running"}))
        return 2
    if os.path.exists(CODE_FILE):
        os.unlink(CODE_FILE)                     # a stale code from an earlier run is never reused
    try:
        r = run(cfg, do_heads="--no-heads" not in argv)
    except Exception as e:                       # loud, never silent
        r = status("failed", step="crash", why=f"{type(e).__name__}: {e}"[:200])
    print(json.dumps({k: v for k, v in r.items() if k != "url"}))
    return 0 if r.get("state") == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
