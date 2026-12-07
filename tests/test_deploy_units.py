"""The systemd units must agree with the code (beta test 2026-12-07: unit tests passed while a fresh install did not run)."""
import _harness_env  # noqa: F401
import configparser
import os
import re

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "deploy")


def _env(path):
    out = {}
    for line in open(path):
        m = re.match(r'\s*Environment="?([A-Z_]+)=(.*?)"?\s*$', line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def _exec_lines():
    for name in os.listdir(D):
        if name.endswith(".service"):
            for line in open(os.path.join(D, name)):
                if line.startswith(("ExecStart=", "ExecStartPre=", "ExecReload=")) and "python" in line:
                    yield name, line.strip()


def test_every_python_service_uses_the_venv():
    lines = list(_exec_lines())
    assert lines
    for name, line in lines:
        assert "%h/harness/.venv/bin/python" in line, (name, line)


def test_head_cmd_is_an_absolute_path_and_path_has_local_bin():
    e = _env(os.path.join(D, "harness-head@.service"))
    assert e["HEAD_CMD"].startswith("%h/.local/bin/claude")
    assert "%h/.local/bin" in e["PATH"].split(":")


def test_main_dropin_puts_the_main_head_where_head_lane_looks():
    e = _env(os.path.join(D, "harness-head@main.service.d", "state.conf"))
    root = "%h/.local/state/harness"
    assert e["HEAD_STATE_DIR"] == root
    assert e["HEAD_SOCKET"] == root + "/head.sock"          # head_lane: main SOCK = STATE_DIR/head.sock
    import head_lane, config
    assert head_lane.SOCK == os.path.join(config.STATE_DIR, "head.sock")


def test_other_lanes_use_their_own_dir():
    e = _env(os.path.join(D, "harness-head@.service"))
    assert e["HEAD_SOCKET"] == "%h/.local/state/harness/%i/head.sock"
