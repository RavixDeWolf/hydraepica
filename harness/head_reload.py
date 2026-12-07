#!/usr/bin/env python3
"""head_reload.py [lane] [--force] - restart a head's claude session so new MCP servers / settings load.
No lane = main. Used by `systemctl --user reload harness-head@<lane>` (ExecReload). One JSON line; exit 0 ok."""
import json
import os
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def sock_path(lane):
    import config
    lane = lane or "main"
    return os.path.join(config.STATE_DIR if lane == "main" else os.path.join(config.STATE_DIR, lane), "head.sock")


def main(argv=None, connect=None):
    argv = sys.argv[1:] if argv is None else argv
    a = [x for x in argv if not x.startswith("--")]
    try:
        c = (connect or socket.socket)(socket.AF_UNIX)
        c.settimeout(120)
        c.connect(sock_path(a[0] if a else ""))
        c.sendall((json.dumps({"t": "reload", "force": "--force" in argv}) + "\n").encode())
        buf = b""
        while b"\n" not in buf:
            ch = c.recv(65536)
            if not ch:
                break
            buf += ch
        c.close()
        r = json.loads(buf.split(b"\n")[0] or b"{}")
    except (OSError, ValueError) as e:
        r = {"t": "error", "error": f"{type(e).__name__}: {e}"}
    print(json.dumps(r))
    return 0 if r.get("t") == "ack" else 1


if __name__ == "__main__":
    sys.exit(main())
