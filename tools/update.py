#!/usr/bin/env python3
"""update.py - bring an installed harness up to date. Run it from the repo, or ask your main head to:

    .venv/bin/python tools/update.py            # pull, show what changed, check; changes nothing outside the repo
    .venv/bin/python tools/update.py --apply    # also install changed units (old ones backed up) and restart

What it does, in order:
  1. Stops if tracked files in the repo were edited by hand (it never overwrites your edits).
  2. git pull --ff-only, then prints the new CHANGELOG lines.
  3. Installs requirements into .venv if requirements.txt changed.
  4. Compares deploy/ with ~/.config/systemd/user/. Without --apply it only lists the differences; with --apply it
     backs the installed copies up to ~/.config/harness/unit-backups/<time>/ and installs the new ones.
  5. Lists head templates that changed (your heads' CLAUDE.md and settings are yours: it never edits them).
  6. Runs tools/preflight.py.
  7. With --apply: daemon-reload, restart the gateway and stage, reload each running head (same conversation).

Exit 0 = up to date and preflight clean; 1 = something needs you (the output says what).
"""
import argparse
import filecmp
import os
import shutil
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.expanduser("~")
UNIT_DIR = os.path.join(HOME, ".config", "systemd", "user")
BACKUPS = os.path.join(HOME, ".config", "harness", "unit-backups")
SYSTEMCTL = ["systemctl", "--user"]


def sh(args, cwd=None, check=True):
    r = subprocess.run(args, cwd=cwd or REPO, capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"{' '.join(args)} failed: {(r.stderr or r.stdout).strip()}")
    return r.stdout.strip()


def say(state, what, fix=""):
    print(f"{state:4} {what}" + (f"\n     -> {fix}" if fix else ""), flush=True)


def local_edits(repo=None):
    """Tracked files changed by hand. Untracked files (your own notes) are fine."""
    repo = repo or REPO
    out = sh(["git", "diff", "--name-only", "HEAD"], cwd=repo)
    return [line for line in out.splitlines() if line.strip()]


def pull(repo=None):
    """-> (old_sha, new_sha). ff-only: a diverged copy stops with a message instead of a merge."""
    repo = repo or REPO
    old = sh(["git", "rev-parse", "HEAD"], cwd=repo)
    sh(["git", "pull", "--ff-only", "-q"], cwd=repo)
    return old, sh(["git", "rev-parse", "HEAD"], cwd=repo)


def changed_files(old, new, repo=None):
    repo = repo or REPO
    return sh(["git", "diff", "--name-only", old, new], cwd=repo).splitlines() if old != new else []


def new_changelog_lines(old, new, repo=None):
    repo = repo or REPO
    if old == new:
        return []
    diff = sh(["git", "diff", "-U0", old, new, "--", "CHANGELOG.md"], cwd=repo)
    return [l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++") and l[1:].strip()]


def unit_files(repo=None):
    """systemd files in deploy/, relative to it: *.service / *.timer and *.d drop-in folders (not templates)."""
    repo = repo or REPO
    base = os.path.join(repo, "deploy")
    out = []
    for root, _dirs, files in os.walk(base):
        for f in files:
            in_dropin = os.path.relpath(root, base).endswith(".d")
            if not (in_dropin or f.endswith((".service", ".timer"))):
                continue
            out.append(os.path.relpath(os.path.join(root, f), base))
    return sorted(out)


def unit_diffs(repo=None, unit_dir=None):
    """-> [(rel, 'new'|'changed')] for deploy/ files missing from or different in the unit folder."""
    repo = repo or REPO
    unit_dir = unit_dir or UNIT_DIR
    out = []
    for rel in unit_files(repo):
        dst = os.path.join(unit_dir, rel)
        if not os.path.exists(dst):
            out.append((rel, "new"))
        elif not filecmp.cmp(os.path.join(repo, "deploy", rel), dst, shallow=False):
            out.append((rel, "changed"))
    return out


def install_units(diffs, repo=None, unit_dir=None, backups=None, stamp=None):
    """Back up the installed copies, then copy the new ones in. -> backup folder (or None if nothing was backed up)."""
    repo = repo or REPO
    unit_dir, backups = unit_dir or UNIT_DIR, backups or BACKUPS
    bdir = os.path.join(backups, stamp or time.strftime("%Y%m%d-%H%M%S"))
    backed = False
    for rel, kind in diffs:
        dst = os.path.join(unit_dir, rel)
        if kind == "changed":
            os.makedirs(os.path.dirname(os.path.join(bdir, rel)), exist_ok=True)
            shutil.copy2(dst, os.path.join(bdir, rel))
            backed = True
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(os.path.join(repo, "deploy", rel), dst)
    return bdir if backed else None


def running_heads():
    out = sh(SYSTEMCTL + ["list-units", "--state=active", "--plain", "--no-legend", "harness-head@*"], check=False)
    return [line.split()[0] for line in out.splitlines() if line.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true", help="install changed units and restart the services")
    a = ap.parse_args(argv)
    need = False

    edits = local_edits()
    if edits:
        say("STOP", "files in the repo were edited by hand: " + ", ".join(edits),
            "keep them with `git stash` (and `git stash pop` after), or undo with `git checkout -- <file>`")
        return 1

    try:
        old, new = pull()
    except RuntimeError as e:
        say("STOP", "git pull failed", str(e))
        return 1
    files = changed_files(old, new)
    if old == new:
        say("OK", f"already up to date ({new[:7]})")
    else:
        say("OK", f"updated {old[:7]} -> {new[:7]}, {len(files)} file(s) changed")
        lines = new_changelog_lines(old, new)
        if lines:
            print("\nWhat's new (CHANGELOG):\n" + "\n".join("  " + l for l in lines) + "\n", flush=True)

    if "requirements.txt" in files:
        pip = os.path.join(REPO, ".venv", "bin", "pip")
        r = subprocess.run([pip, "install", "-q", "-r", "requirements.txt"], cwd=REPO, capture_output=True, text=True)
        if r.returncode:
            say("FIX", "installing requirements failed", (r.stderr or r.stdout).strip()[-300:])
            need = True
        else:
            say("OK", "requirements installed")

    diffs = unit_diffs()
    if not diffs:
        say("OK", "installed units match deploy/")
    elif a.apply:
        b = install_units(diffs)
        say("OK", "installed " + ", ".join(f"{r} ({k})" for r, k in diffs) + (f"; old copies in {b}" if b else ""))
    else:
        say("FIX", "units differ from deploy/: " + ", ".join(f"{r} ({k})" for r, k in diffs),
            "run again with --apply (old copies are backed up first)")
        need = True

    tmpl = [f for f in files if f.startswith("harness/templates/")]
    if tmpl:
        say("NOTE", "head templates changed: " + ", ".join(tmpl),
            "your heads keep their own CLAUDE.md and settings; compare with `git diff "
            f"{old[:7]} {new[:7]} -- harness/templates` and copy over what you want")

    print(flush=True)
    pf = subprocess.run([sys.executable, os.path.join(REPO, "tools", "preflight.py")], cwd=REPO)
    need = need or pf.returncode != 0
    print()

    if a.apply:
        sh(SYSTEMCTL + ["daemon-reload"], check=False)
        heads = running_heads()
        for u in ("harness-stage", "harness-gateway"):
            r = subprocess.run(SYSTEMCTL + ["restart", u], capture_output=True, text=True)
            need = need or r.returncode != 0
            say("OK" if r.returncode == 0 else "FIX", f"restart {u}", (r.stderr or "").strip())
        for h in heads:
            r = subprocess.run(SYSTEMCTL + ["reload", h], capture_output=True, text=True)
            need = need or r.returncode != 0
            say("OK" if r.returncode == 0 else "FIX", f"reload {h} (same conversation)", (r.stderr or "").strip())
    elif old != new:
        say("NOTE", "the services still run the old code",
            "run again with --apply, or restart them yourself: systemctl --user restart harness-gateway harness-stage")
    return 1 if need else 0


if __name__ == "__main__":
    sys.exit(main())
