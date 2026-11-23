"""/auth: renew the Claude login from the chat (harness/login)."""
import _harness_env  # noqa: F401
import os, sys, stat, tempfile, time
os.environ["HARNESS_LOGIN_STATE"] = tempfile.mkdtemp(prefix="loginstate_")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "harness", "login"))
import login_renew as ca  # noqa: E402
import login_cmd as ac  # noqa: E402
OWNER = ca.config.OWNER_ID

CODE = "AbCdEfGhIjKlMnOpQrStUvWxYz0123#stateSTATE12"
OWNER_DM = {"from": {"id": OWNER}, "chat": {"id": OWNER, "type": "private"}, "message_id": 7}


def setup_function(_):
    for f in (ca.STATUS, ca.CODE_FILE):
        if os.path.exists(f): os.unlink(f)


def test_find_code_tolerates_phone_whitespace():
    assert ca.find_code("here:\n AbCdEfGhIjKlMnOpQr StUvWxYz0123#stateSTATE12 ") == CODE
    assert ca.find_code("123456") is None and ca.find_code("hello # world") is None


def test_put_code_only_when_waiting_and_0600():
    assert ca.put_code(CODE)[0] is False                      # nothing waiting
    ca.status("need_code", url="https://claude.ai/oauth/authorize?x=1")
    assert ca.put_code("nope")[0] is False
    assert ca.put_code(CODE) == (True, "ok")
    assert stat.S_IMODE(os.stat(ca.CODE_FILE).st_mode) == 0o600
    assert CODE not in open(ca.LOG).read()                     # never logged
    assert ca.take_code(wait_s=1) == CODE and not os.path.exists(ca.CODE_FILE)


def test_take_code_times_out():
    t = [0]
    assert ca.take_code(wait_s=5, sleep=lambda s: t.__setitem__(0, t[0] + 1), now=lambda: t[0]) is None


def test_find_url():
    assert ca.find_url("open https://claude.ai/oauth/authorize?code=true&x=y now") == "https://claude.ai/oauth/authorize?code=true&x=y"


def test_stuck_heads_reads_screen():
    d = tempfile.mkdtemp()
    for lane in ("a", "b", "c"):
        os.makedirs(os.path.join(d, lane)); open(os.path.join(d, lane, "head.sock"), "w").close()
    screens = {"a": {"state": "idle", "tail": ["API Error: 401 authentication_failed"]},
               "b": {"state": "idle", "tail": ["❯ "]}, "c": {"state": "login_required", "tail": []}}
    req = lambda sock, r: screens[os.path.basename(os.path.dirname(sock))]
    assert [x[0] for x in ca.stuck_heads(req=req, heads_dir=d)] == ["a", "c"]


def test_revive_restarts_then_notes_main_last():
    calls, sent = [], []
    class R: returncode = 0; stderr = ""
    def sh(a, **k): calls.append(a[-1]); return R()
    def req(sock, r, timeout=10):
        if r["t"] == "send": sent.append(sock); return {"t": "ack"}
        return {"state": "idle"}
    res = ca.revive([("main", "s0", "harness-head@main.service"), ("den", "s1", "harness-head@den.service")],
                    req=req, sh=sh, sleep=lambda s: None)
    assert calls == ["harness-head@den.service", "harness-head@main.service"]
    assert res == {"den": "back", "main": "back"} and sent == ["s1", "s0"]


def test_handle_ignores_strangers_and_groups():
    r = lambda *a: None
    assert ac.handle({"from": {"id": 333333333}, "chat": {"type": "private"}, "text": "/auth"}, "t", r, r) is False
    assert ac.handle({"from": {"id": OWNER}, "chat": {"type": "supergroup"}, "text": "/auth"}, "t", r, r) is False


def test_handle_code_consumed_and_deleted():
    replies, api = [], []
    ca.status("need_code", url="u")
    m = dict(OWNER_DM, text=CODE)
    assert ac.handle(m, "t", lambda t, m, x: replies.append(x), lambda t, meth, **k: api.append((meth, k))) is True
    assert api == [("deleteMessage", {"chat_id": OWNER, "message_id": 7})] and "Got the code" in replies[0]
    assert ac.handle(dict(OWNER_DM, text="hello"), "t", lambda *a: None, lambda *a, **k: None) is False


def test_handle_code_not_taken_when_nothing_waiting():
    assert ac.handle(dict(OWNER_DM, text=CODE), "t", lambda *a: None, lambda *a, **k: None) is False


def test_auth_spawns_detached():
    spawned = []
    class P: pass
    assert ac.handle(dict(OWNER_DM, text="/auth"), "t", lambda *a: None, None,
                     spawn=lambda a, **k: spawned.append(k) or P(), wait_s=0) is True
    assert spawned and spawned[0]["start_new_session"] is True


def test_find_url_strips_terminal_hyperlink():
    u = "https://claude.ai/oauth/authorize?code=true&state=abc"
    raw = f"Browser didn't open? \x1b]8;;{u}\x1b\\{u}\x1b]8;;\x1b\\\n"
    assert ca.find_url(raw) == u


def test_pretty_time_local_zone():
    old = os.environ.get("TZ"); os.environ["TZ"] = "America/Chicago"; time.tzset()
    try:
        assert ca.pretty_time("2026-12-22T23:19:49.035Z") == "Dec 22, 5:19 pm CST"
    finally:
        os.environ.pop("TZ") if old is None else os.environ.__setitem__("TZ", old); time.tzset()


def test_heads_lists_lane_folders(tmp_path):
    for lane in ("main", "den"):
        (tmp_path / lane).mkdir(); (tmp_path / lane / "head.sock").write_text("")
    assert ca.heads(str(tmp_path)) == [("den", str(tmp_path / "den" / "head.sock"), "harness-head@den.service"),
                                       ("main", str(tmp_path / "main" / "head.sock"), "harness-head@main.service")]


def test_gateway_routes_auth_before_heads():
    import head_lane as hl
    seen = []
    real = sys.modules.get("login_cmd")
    class Fake:
        @staticmethod
        def handle(m, tok, reply, api): seen.append(m["text"]); return True
    sys.modules["login_cmd"] = Fake
    try:
        assert hl.handle(dict(OWNER_DM, text="/auth"), "t") is True
    finally:
        sys.modules.pop("login_cmd") if real is None else sys.modules.__setitem__("login_cmd", real)
    assert seen == ["/auth"]


def test_broken_login_module_never_takes_the_gateway_down():
    import head_lane as hl
    said = []
    real_mod, real_reply = sys.modules.get("login_cmd"), hl.tgapi._reply
    class Broken:
        @staticmethod
        def handle(*a): raise RuntimeError("boom")
    sys.modules["login_cmd"] = Broken; hl.tgapi._reply = lambda tok, m, t: said.append(t)
    try:
        assert hl.handle(dict(OWNER_DM, text="/auth"), "t") is True
    finally:
        hl.tgapi._reply = real_reply
        sys.modules.pop("login_cmd") if real_mod is None else sys.modules.__setitem__("login_cmd", real_mod)
    assert "broken" in said[0]


def test_find_url_takes_the_visible_link_not_the_wrapper():
    old, new = "https://claude.ai/oauth/authorize?state=old", "https://claude.ai/oauth/authorize?state=new"
    assert ca.find_url(f"\x1b]8;;{old}\x07{new}\x1b]8;;\x07") == new
