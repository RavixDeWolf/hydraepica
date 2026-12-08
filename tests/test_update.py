"""update.py: pull, show what changed, install units only with --apply (backing up the old ones)."""
import _harness_env  # noqa: F401
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import update  # noqa: E402

GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]


def _git(cwd, *a):
    return subprocess.run(GIT + list(a), cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(text)


def _repos():
    """An 'upstream' with one commit and a clone of it, like an installed copy."""
    d = tempfile.mkdtemp()
    up = os.path.join(d, "up")
    os.makedirs(up)
    _git(up, "init", "-q", "-b", "main")
    _write(os.path.join(up, "CHANGELOG.md"), "# Changelog\n\n- first\n")
    _write(os.path.join(up, "deploy", "a.service"), "v1\n")
    _write(os.path.join(up, "deploy", "a@main.service.d", "state.conf"), "s1\n")
    _write(os.path.join(up, "deploy", "tools.json.template"), "not a unit\n")
    _git(up, "add", "-A")
    _git(up, "commit", "-qm", "one")
    clone = os.path.join(d, "clone")
    subprocess.run(["git", "clone", "-q", up, clone], check=True)
    return d, up, clone


def test_pull_reports_new_changelog_lines_and_changed_files():
    _d, up, clone = _repos()
    _write(os.path.join(up, "CHANGELOG.md"), "# Changelog\n\n- second thing\n- first\n")
    _write(os.path.join(up, "harness", "templates", "head_settings.json"), "{}\n")
    _git(up, "add", "-A")
    _git(up, "commit", "-qm", "two")
    old, new = update.pull(clone)
    assert old != new and new == _git(up, "rev-parse", "HEAD")
    assert update.new_changelog_lines(old, new, clone) == ["- second thing"]
    assert "harness/templates/head_settings.json" in update.changed_files(old, new, clone)
    assert update.pull(clone)[0] == update.pull(clone)[1]          # second pull: nothing new


def test_hand_edits_to_tracked_files_are_found_but_untracked_notes_are_not():
    _d, _up, clone = _repos()
    _write(os.path.join(clone, "my-notes.txt"), "mine\n")
    assert update.local_edits(clone) == []
    _write(os.path.join(clone, "deploy", "a.service"), "edited\n")
    assert update.local_edits(clone) == ["deploy/a.service"]


def test_units_new_and_changed_are_listed_then_installed_with_a_backup():
    d, _up, clone = _repos()
    units, backups = os.path.join(d, "units"), os.path.join(d, "bk")
    _write(os.path.join(units, "a.service"), "old\n")
    diffs = update.unit_diffs(clone, units)
    assert diffs == [("a.service", "changed"), ("a@main.service.d/state.conf", "new")]
    b = update.install_units(diffs, clone, units, backups, stamp="t1")
    assert open(os.path.join(b, "a.service")).read() == "old\n"                     # old copy kept
    assert open(os.path.join(units, "a.service")).read() == "v1\n"
    assert open(os.path.join(units, "a@main.service.d", "state.conf")).read() == "s1\n"
    assert update.unit_diffs(clone, units) == []


def test_only_new_units_means_no_backup_folder():
    d, _up, clone = _repos()
    units = os.path.join(d, "units")
    assert update.install_units(update.unit_diffs(clone, units), clone, units, os.path.join(d, "bk"), "t") is None


def test_without_apply_nothing_outside_the_repo_changes(monkeypatch):
    d, _up, clone = _repos()
    units = os.path.join(d, "units")
    _write(os.path.join(units, "a.service"), "old\n")
    monkeypatch.setattr(update, "REPO", clone)
    monkeypatch.setattr(update, "UNIT_DIR", units)
    monkeypatch.setattr(update, "BACKUPS", os.path.join(d, "bk"))
    _write(os.path.join(clone, "tools", "preflight.py"), "import sys; sys.exit(0)\n")
    subprocess.run(GIT + ["add", "-A"], cwd=clone, check=True)
    subprocess.run(GIT + ["commit", "-qm", "stub"], cwd=clone, check=True)
    assert update.main([]) == 1                                          # units differ: needs --apply
    assert open(os.path.join(units, "a.service")).read() == "old\n"
    assert not os.path.exists(os.path.join(d, "bk"))


def test_a_diverged_copy_stops_instead_of_merging():
    _d, up, clone = _repos()
    for repo, name in ((up, "theirs"), (clone, "mine")):
        _write(os.path.join(repo, name + ".txt"), name)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-qm", name)
    before = _git(clone, "rev-parse", "HEAD")
    try:
        update.pull(clone)
        raise AssertionError("pull should have refused")
    except RuntimeError:
        pass
    assert _git(clone, "rev-parse", "HEAD") == before
