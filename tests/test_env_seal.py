"""Running the suite from inside a live head must not touch that head: its HEAD_* variables are dropped first."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))


def test_a_live_heads_state_dir_is_never_used():
    live = tempfile.mkdtemp()
    env = dict(os.environ, HEAD_STATE_DIR=live, HEAD_LANE="live", HEADSAFE_SOCK="/live.sock")
    code = ("import _harness_env, os, sys; sys.path.insert(0, os.path.join('..', 'harness', 'hooks')); import head_hook as H; "
            "H.append({'event': 'x'}); print(H.D); print(os.environ.get('HEAD_LANE'), os.environ.get('HEADSAFE_SOCK'))")
    out = subprocess.run([sys.executable, "-c", code], cwd=HERE, env=env, capture_output=True, text=True, check=True).stdout
    assert live not in out and "None None" in out
    assert os.listdir(live) == []
