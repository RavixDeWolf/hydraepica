"""A transient network error while fetching a user's media is retried; a refusal is not; no empty file is left."""
import _harness_env  # noqa: F401  throwaway config + state (must be first)
import importlib.util
import os
import sys
import tempfile
import urllib.error

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "harness"))
import tgapi as _real  # noqa: E402


def _fresh():                                     # other suites replace tgapi._reply etc. with fakes
    spec = importlib.util.spec_from_file_location("tgapi_fresh", _real.__file__)
    f = importlib.util.module_from_spec(spec); spec.loader.exec_module(f)
    f._log = lambda *a, **k: None
    return f


@pytest.fixture
def pl():
    return _fresh()


def test_transient_getfile_is_retried(pl, monkeypatch):
    calls = {"n": 0}
    def cloud():
        calls["n"] += 1
        if calls["n"] < 3:
            raise urllib.error.URLError("_ssl.c:983: The handshake operation timed out")
        return {"result": {"file_path": "videos/x.mp4"}}
    d = os.path.join(tempfile.mkdtemp(), "v.mp4")
    monkeypatch.setattr(pl.urllib.request, "urlretrieve", lambda u, p: open(p, "wb").write(b"data"))
    pl._download("T", "F", d, cloud=cloud, sleep=lambda s: None)
    assert calls["n"] == 3 and open(d, "rb").read() == b"data"


def test_transient_file_fetch_is_retried(pl, monkeypatch):
    n = {"c": 0}
    def get(u, p):
        n["c"] += 1
        if n["c"] == 1:
            raise TimeoutError("read timed out")
        open(p, "wb").write(b"ok")
    monkeypatch.setattr(pl.urllib.request, "urlretrieve", get)
    d = os.path.join(tempfile.mkdtemp(), "v.mp4")
    pl._download("T", "F", d, cloud=lambda: {"result": {"file_path": "a"}}, sleep=lambda s: None)
    assert n["c"] == 2 and open(d, "rb").read() == b"ok"


def test_gives_up_and_leaves_no_file(pl, monkeypatch):
    d = os.path.join(tempfile.mkdtemp(), "v.mp4")
    def boom(u, p):
        open(p, "wb").close()
        raise urllib.error.URLError("timed out")
    monkeypatch.setattr(pl.urllib.request, "urlretrieve", boom)
    with pytest.raises(urllib.error.URLError):
        pl._download("T", "F", d, cloud=lambda: {"result": {"file_path": "a"}}, sleep=lambda s: None)
    assert not os.path.exists(d)


def test_retry_is_bounded(pl):
    n = {"c": 0}
    def f():
        n["c"] += 1
        raise ConnectionResetError("reset")
    with pytest.raises(ConnectionResetError):
        pl._retry(f, "x", sleep=lambda s: None)
    assert n["c"] == 4


def test_400_goes_local_without_retry(pl):
    n = {"c": 0}
    def cloud():
        n["c"] += 1
        raise urllib.error.HTTPError("u", 400, "file is too big", None, None)
    d = os.path.join(tempfile.mkdtemp(), "v.mp4")
    pl._download("T", "F", d, cloud=cloud, local=lambda t, f: "/src", copy=lambda s, t: open(t, "wb").write(b"big"),
                 sleep=lambda s: None)
    assert n["c"] == 1 and open(d, "rb").read() == b"big"


def test_reply_raise_flag(pl, monkeypatch):
    def api(*a, **k): raise urllib.error.URLError("down")
    monkeypatch.setattr(pl, "_api", api)
    m = {"chat": {"id": 111111111}, "message_id": 2}
    pl._reply("T", m, "x")                        # default: swallowed, logged
    with pytest.raises(urllib.error.URLError):
        pl._reply("T", m, "x", raise_=True)
