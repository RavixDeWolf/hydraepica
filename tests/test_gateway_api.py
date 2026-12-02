"""gateway.api: a stalled connect/TLS handshake to Telegram must fail in connect_timeout, not http_timeout."""
import _harness_env  # noqa: F401
import inspect
import json
import socket
import threading
import time
import urllib.error

import pytest

import gateway as g


@pytest.fixture
def stall_server():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(5)
    held = []

    def run():
        while True:
            try:
                c, _ = s.accept()       # accept, never speak TLS = a stalled handshake
                held.append(c)
            except OSError:
                return
    threading.Thread(target=run, daemon=True).start()
    yield s.getsockname()[1]
    s.close()
    for c in held:
        c.close()


def test_stalled_handshake_gives_up_at_connect_timeout(monkeypatch, stall_server):
    monkeypatch.setattr(g, "API_HOST", "127.0.0.1")
    monkeypatch.setattr(g, "API_PORT", stall_server)
    t = time.time()
    with pytest.raises(OSError):
        g.api("getUpdates", http_timeout=20, connect_timeout=1)
    assert time.time() - t < 4, "handshake stall waited for http_timeout instead of connect_timeout"


def test_default_connect_timeout_is_short():
    assert inspect.signature(g.api).parameters["connect_timeout"].default <= 8


class _Resp:
    def __init__(self, status, body):
        self.status, self.reason, self.headers, self._b = status, "x", {}, body

    def read(self):
        return self._b


class _Conn:
    """Stands in for HTTPSConnection after the handshake; records the request and its read timeout."""
    last = None

    def __init__(self, host, port, timeout=None, context=None):
        self.connect_timeout, self.sock = timeout, self
        _Conn.last = self

    def connect(self):
        pass

    def settimeout(self, t):
        self.read_timeout = t

    def request(self, verb, path, body=None, headers=None):
        self.verb, self.path, self.body = verb, path, json.loads(body)

    def getresponse(self):
        return _Resp(self.status, self.reply)

    def close(self):
        self.closed = True


def _fake(monkeypatch, status, reply):
    import http.client
    _Conn.status, _Conn.reply = status, reply
    monkeypatch.setattr(http.client, "HTTPSConnection", _Conn)


def test_request_shape_and_read_timeout(monkeypatch):
    _fake(monkeypatch, 200, b'{"ok": true, "result": []}')
    assert g.api("getUpdates", http_timeout=35, offset=7) == {"ok": True, "result": []}
    c = _Conn.last
    assert (c.verb, c.path.endswith("/getUpdates"), c.body) == ("POST", True, {"offset": 7})
    assert (c.connect_timeout, c.read_timeout, c.closed) == (6, 35, True)


def test_non_200_raises_http_error_without_the_token(monkeypatch):
    _fake(monkeypatch, 409, b'{"ok": false}')
    with pytest.raises(urllib.error.HTTPError) as e:
        g.api("getUpdates")
    assert e.value.code == 409 and g.TOK not in e.value.filename
