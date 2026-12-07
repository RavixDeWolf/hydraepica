"""preflight: the setup check added after the first outside beta test (2026-12-07)."""
import _harness_env  # noqa: F401
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import preflight  # noqa: E402


def _run(fn, *a):
    preflight.results.clear()
    fn(*a)
    return list(preflight.results)


def test_secrets_env_fills_missing_vars_only():
    d = tempfile.mkdtemp()
    p = os.path.join(d, "secrets.env")
    open(p, "w").write("# c\nHARNESS_BOT_TOKEN='abc'\nOTHER=1\n")
    env = {"OTHER": "keep"}
    assert preflight.load_secrets_env(p, env)
    assert env == {"HARNESS_BOT_TOKEN": "abc", "OTHER": "keep"}
    assert not preflight.load_secrets_env(os.path.join(d, "none"), {})


def test_units_flag_system_python_and_missing_main_override(monkeypatch):
    d = tempfile.mkdtemp()
    monkeypatch.setattr(preflight, "UNIT_DIR", d)
    for n in ("harness-gateway.service", "harness-stage.service", "harness-head@.service"):
        open(os.path.join(d, n), "w").write("ExecStart=/usr/bin/python3 x\n" if "gateway" in n else "ok\n")
    r = _run(preflight.check_units)
    assert r[0] == "FIX" and r[1] == "OK" and r[2] == "OK"
    assert r[3] == "FIX"                                   # no harness-head@main.service.d/state.conf
    os.makedirs(os.path.join(d, "harness-head@main.service.d"))
    open(os.path.join(d, "harness-head@main.service.d", "state.conf"), "w").write("x")
    assert _run(preflight.check_units)[3] == "OK"


def test_missing_unit_dir_is_a_fix(monkeypatch):
    monkeypatch.setattr(preflight, "UNIT_DIR", os.path.join(tempfile.mkdtemp(), "nope"))
    assert _run(preflight.check_units) == ["FIX"]


def test_permission_mode_must_ask(monkeypatch):
    class C:
        WORK_ROOT = tempfile.mkdtemp()
    s = os.path.join(C.WORK_ROOT, "main", ".claude")
    os.makedirs(s)
    for mode, want in (("bypassPermissions", "FIX"), (None, "FIX"), ("default", "OK")):
        perms = {"defaultMode": mode} if mode else {}
        json.dump({"permissions": perms}, open(os.path.join(s, "settings.json"), "w"))
        assert _run(preflight.check_head_dir, C) == [want], mode


def test_template_asks_before_risky_tools():
    t = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "harness", "templates", "head_settings.json")
    assert json.load(open(t))["permissions"]["defaultMode"] == "default"


def test_topics_off_is_a_fix_and_enable_turns_them_on(monkeypatch):
    class C:
        @staticmethod
        def bot_token():
            return "T"
    state = {"on": False, "set": []}

    def tg(token, method, **kw):
        if method == "setMySettings":
            state["set"].append(kw)
            state["on"] = True
            return {"ok": True}
        return {"result": {"username": "b", "has_topics_enabled": state["on"]}}
    monkeypatch.setattr(preflight, "tg", tg)
    monkeypatch.setattr(preflight, "load_secrets_env", lambda *a: True)
    assert _run(preflight.check_telegram, C, False) == ["OK", "FIX"]
    assert state["set"] == []
    assert _run(preflight.check_telegram, C, True) == ["OK", "OK"]
    assert state["set"][0]["has_topics_enabled"] is True
