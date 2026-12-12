"""Running the suite from inside a live head must not touch that head: its settings are dropped first."""
import _harness_env  # noqa: F401
import glob, os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))


def test_a_live_heads_state_dir_is_never_used():
    live = tempfile.mkdtemp()
    env = dict(os.environ, HEAD_STATE_DIR=live, HEAD_LANE="live", HEADSAFE_SOCK="/live.sock")
    code = ("import _harness_env, os, sys; sys.path.insert(0, os.path.join('..', 'harness', 'hooks')); import head_hook as H; "
            "H.append({'event': 'x'}); print(H.D); print(os.environ.get('HEAD_LANE'), os.environ.get('HEADSAFE_SOCK'))")
    out = subprocess.run([sys.executable, "-c", code], cwd=HERE, env=env, capture_output=True, text=True, check=True).stdout
    assert live not in out and "None None" in out
    assert os.listdir(live) == []


def test_every_setting_the_code_reads_is_sealed():
    """A new environment variable in harness/ must be sealed in _harness_env.py, or listed here as harmless."""
    harmless = {"PATH", "TZ", "USER", "SSH_CLIENT", "HOME", "SHIP_CHECK_MUTATING"}   # the last is an on/off flag
    read = set()
    for f in glob.glob(os.path.join(HERE, "..", "harness", "**", "*.py"), recursive=True):
        with open(f) as fh:
            read |= set(re.findall(r"""(?:environ(?:\.get\(|\.setdefault\(|\.pop\(|\[)|getenv\()\s*['"]([A-Z][A-Z0-9_]+)""", fh.read()))
    assert "HEAD_STATE_DIR" in read and "STAGE_STATE" in read          # the search itself works
    loose = sorted(v for v in read - harmless if not v.startswith(_harness_env.SEALED))
    assert loose == []


def test_live_settings_and_the_real_home_are_replaced():
    live = tempfile.mkdtemp()
    env = dict(os.environ, HOME=live, STAGE_STATE=live, HARNESS_STATE_DIR=live, BG_RUNS=live + "/bg", HARNESS_BOT_TOKEN="999:live")
    code = "import _harness_env, os; print([k for k, v in os.environ.items() if %r in v or v == '999:live'])" % live
    out = subprocess.run([sys.executable, "-c", code], cwd=HERE, env=env, capture_output=True, text=True, check=True).stdout
    assert out.strip() == "[]"
