# Keeping up to date

New fixes and features land in the repo often. `tools/update.py` brings your copy up to date and tells you what
changed.

## The easy way: ask your agent

Send this in any topic:

> Update the harness: run `.venv/bin/python tools/update.py` in ~/harness, tell me what's new and anything it says
> needs fixing. If it all looks fine, run it again with `--apply`.

The first run changes nothing outside the repo, so it's safe to ask for any time.

**First time only:** installs from before 2026-12-08 don't have `tools/update.py` yet. Run `git pull` in the repo
once to get it.

## By hand

```bash
cd ~/harness
.venv/bin/python tools/update.py            # pull, show what's new, check
.venv/bin/python tools/update.py --apply    # also install changed services and restart
```

What it does:

1. **Stops if you edited files in the repo.** It never overwrites your edits. Keep them with `git stash` (and
   `git stash pop` afterwards), or undo them with `git checkout -- <file>`. Files you added yourself are fine.
2. **Pulls** the new version and prints the new lines from `CHANGELOG.md`.
3. **Installs** new Python packages if `requirements.txt` changed.
4. **Compares the services** in `deploy/` with the ones in `~/.config/systemd/user/`. Without `--apply` it only lists
   the differences. With `--apply` it copies the old ones to `~/.config/harness/unit-backups/<time>/` first, then
   installs the new ones.
5. **Lists changed head templates.** Your heads' `CLAUDE.md` and settings are yours, so it never edits them. It
   shows the `git diff` command to see what changed; copy over what you want.
6. **Runs `tools/preflight.py`**, the setup check.
7. **With `--apply`, restarts** the gateway and the stage and reloads each running head. Heads keep their
   conversations.

It exits 0 when everything is up to date and the setup check is clean, 1 when something needs you.

## Undoing an update

```bash
git log --oneline -5                  # find the version you were on
git checkout <sha>                    # go back to it
cp -r ~/.config/harness/unit-backups/<time>/* ~/.config/systemd/user/   # if --apply installed new services
systemctl --user daemon-reload && systemctl --user restart harness-gateway harness-stage
```

`git checkout main` (then `tools/update.py`) brings you forward again.
