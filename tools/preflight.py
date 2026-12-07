#!/usr/bin/env python3
"""preflight.py - check a fresh install before (or after) starting the services. Run it from the repo:

    .venv/bin/python tools/preflight.py                 # check only
    .venv/bin/python tools/preflight.py --enable-topics # also turn on topics in the bot's private chat

One line per check: OK, FIX (with what to do) or SKIP. Exit 0 = nothing to fix. Never prints the bot token.
Added after the first outside beta test (2026-12-07), where unit tests passed but a fresh install needed hand fixes.
"""
import json
import os
import shutil
import subprocess
import sys
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "harness"))
HOME = os.path.expanduser("~")
UNIT_DIR = os.path.join(HOME, ".config", "systemd", "user")
SECRETS = os.path.join(HOME, ".config", "harness", "secrets.env")

results = []


def say(state, what, fix=""):
    results.append(state)
    print(f"{state:4} {what}" + (f"\n     -> {fix}" if fix else ""))


def load_secrets_env(path=SECRETS, environ=os.environ):
    """Fill missing env vars from secrets.env (what the gateway unit's EnvironmentFile does). -> True if read."""
    try:
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
        return True
    except OSError:
        return False


def tg(token, method, **kw):
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}", data=json.dumps(kw).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def unit_text(name):
    try:
        return open(os.path.join(UNIT_DIR, name)).read()
    except OSError:
        return None


def check_tools():
    for exe in ("tmux", "ffmpeg"):
        if shutil.which(exe):
            say("OK", f"{exe} installed")
        else:
            say("FIX", f"{exe} not found", f"sudo apt install {exe}")
    py = os.path.join(REPO, ".venv", "bin", "python")
    if os.path.exists(py):
        say("OK", "virtual environment at .venv")
    else:
        say("FIX", "no .venv in the repo", "python3 -m venv .venv && .venv/bin/pip install -r requirements.txt")
    if REPO != os.path.join(HOME, "harness"):
        say("FIX", f"repo is at {REPO}; the units expect ~/harness", "clone (or move) it to ~/harness")


def check_config():
    try:
        import config
    except (Exception, SystemExit) as e:
        say("FIX", f"config did not load: {e}", "cp config.example.toml ~/.config/harness/config.toml and edit it")
        return None
    say("OK", f"config loads ({config.PATH})")
    if config.OWNER_ID in (111111111,):
        say("FIX", "owner_id is still the example id", "put your own Telegram id (ask @userinfobot) in [telegram] owner_id")
    if config.OWNER_ID not in config.USERS:
        say("FIX", "owner_id is not in [[users]]", "add a [[users]] entry with your id")
    extra = [i for i in config.USERS if i in (222222222, 333333333)]
    if extra:
        say("FIX", "the example user 'sam' is still allowed", "delete the sample [[users]] entries you don't need")
    return config


def check_telegram(config, enable_topics):
    have = load_secrets_env()
    try:
        token = config.bot_token()
    except (Exception, SystemExit):
        token = None
    if not token:
        say("FIX", "no bot token", f"put HARNESS_BOT_TOKEN=<token from @BotFather> in {SECRETS} (chmod 600)"
            + ("" if have else "; that file does not exist yet"))
        return
    try:
        me = tg(token, "getMe").get("result") or {}
    except Exception as e:
        say("FIX", f"Telegram refused the token ({type(e).__name__})", "check the token from @BotFather")
        return
    say("OK", f"bot token works (@{me.get('username')})")
    if me.get("has_topics_enabled") is None:
        say("SKIP", "Telegram did not say whether topics are on", "make sure your chat with the bot shows topics")
    elif me.get("has_topics_enabled"):
        say("OK", "topics are on in the bot's private chat")
    elif enable_topics:
        try:
            tg(token, "setMySettings", has_topics_enabled=True, allows_users_to_create_topics=True)
            on = tg(token, "getMe").get("result", {}).get("has_topics_enabled")
            say("OK" if on else "FIX", "turned topics on" if on else "asked Telegram to turn topics on; still off",
                "" if on else "try BotFather's bot settings")
        except Exception as e:
            say("FIX", f"could not turn topics on ({type(e).__name__})", "try BotFather's bot settings")
    else:
        say("FIX", "topics are off in the bot's private chat", "run again with --enable-topics")


def check_claude(config):
    cli = os.path.expanduser((config.section("head").get("cli") if config else None) or "~/.local/bin/claude")
    if not os.access(cli, os.X_OK):
        say("FIX", f"Claude Code not found at {cli}", "install Claude Code, or set [head] cli to its full path")
        return
    say("OK", f"Claude Code at {cli}")
    if os.path.exists(os.path.join(HOME, ".claude", ".credentials.json")):
        say("OK", "Claude Code has saved credentials")
    else:
        say("SKIP", "can't tell whether Claude Code is logged in",
            "run `claude` once in a terminal: log in, pick a theme, accept the security note and trust ~/heads/main")
    unit = unit_text("harness-head@.service") or ""
    if unit and cli not in unit.replace("%h", HOME):
        say("FIX", "the head unit starts a different claude than [head] cli",
            "edit HEAD_CMD in ~/.config/systemd/user/harness-head@.service to that path")


def check_head_dir(config):
    root = config.WORK_ROOT if config else os.path.join(HOME, "heads")
    s = os.path.join(root, "main", ".claude", "settings.json")
    try:
        mode = json.load(open(s)).get("permissions", {}).get("defaultMode")
    except (OSError, ValueError):
        say("FIX", f"no {s}", "copy harness/templates/head_settings.json there (see README)")
        return
    if mode in (None, "bypassPermissions", "auto"):
        say("FIX", f"main head permission mode is {mode or 'not set'}",
            'set "defaultMode": "default" in permissions so risky tools ask you first')
    else:
        say("OK", f"main head permission mode: {mode}")


def check_units():
    if not os.path.isdir(UNIT_DIR):
        say("FIX", f"{UNIT_DIR} does not exist", f"mkdir -p {UNIT_DIR}")
        return
    for name in ("harness-gateway.service", "harness-stage.service", "harness-head@.service"):
        txt = unit_text(name)
        if txt is None:
            say("FIX", f"{name} not installed", f"cp deploy/{name} {UNIT_DIR}/")
        elif "/usr/bin/python3" in txt:
            say("FIX", f"{name} runs the system python, not .venv", f"cp deploy/{name} {UNIT_DIR}/ (newer copy)")
        else:
            say("OK", f"{name} installed")
    dropin = os.path.join(UNIT_DIR, "harness-head@main.service.d", "state.conf")
    if os.path.exists(dropin):
        say("OK", "main head state folder override installed")
    else:
        say("FIX", "main head override missing (its socket would be in the wrong folder)",
            f"cp -r 'deploy/harness-head@main.service.d' {UNIT_DIR}/")
    user = os.environ.get("USER") or ""
    try:
        linger = subprocess.run(["loginctl", "show-user", user, "-p", "Linger"], capture_output=True, text=True,
                                timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        linger = ""
    if linger == "Linger=yes":
        say("OK", "lingering on (the heads keep running after you log out)")
    else:
        say("FIX", "lingering is off: the heads stop when you log out", f"sudo loginctl enable-linger {user}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if os.geteuid() == 0:
        say("FIX", "running as root", "run the harness as an ordinary, non-admin user made for it")
    check_tools()
    config = check_config()
    if config:
        check_telegram(config, "--enable-topics" in argv)
    check_claude(config)
    check_head_dir(config)
    check_units()
    n = results.count("FIX")
    print(f"\n{n} to fix" if n else "\nAll checks passed.")
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
