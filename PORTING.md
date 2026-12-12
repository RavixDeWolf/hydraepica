# Porting ledger

Lab features that are not in the public core yet. Each one is tagged `hydra:core` (it belongs here) or `hydra:plugin`
(optional, shipped here but off by default). Lab-only features (`hydra:lab`) are not listed.

| Feature | Tag | Notes |
|---|---|---|
| Re-check holds a clock time or ETA given without reading the clock | hydra:core | Waiting: the lab is still fixing its timing bug |

## Ported

| Feature | Tag | Where |
|---|---|---|
| `/ram /vram /storage /load /loadavg` | hydra:core | `harness/hostload.py`; machines from `[machines]` in the config, Linux / Mac / Windows |
| Still-working lines, long replies delivered, refused reply resent, drop / rate-limit retry + Try again | hydra:core | `harness/head_lane.py` |
| Auto-mode refusals said in the thread | hydra:core | `PermissionDenied` hook event, said by the lane |
| Late (follow-up) replies send their `MEDIA:` files | hydra:core | `relay_followups` in `harness/head_lane.py` |
| Progress cards: one per job, locked state file, already-removed cards not retried | hydra:core | `harness/tg/tg.py`, `harness/tg/bg.py` |
| `handoff.py --from <automation>`: a timer wakes its own head | hydra:core | `harness/tg/handoff.py` |
| Fix hints from a lessons DB on a failed command | hydra:plugin | `harness/hooks/fixhint.py` (off until `fixhint.py add`), `PostToolUseFailure` in `templates/head_settings.json` |
| Idle sleep: your own helpers ignored, kept-awake reason logged | hydra:core | `HEAD_SLEEP_HELPERS` in `deploy/harness-head@.service` |
| Demo-safe leak check (reply text, OCR of images, step labels, mid-turn sends) | hydra:core | `harness/hooks/leakcheck.py`, names in `[leakcheck]` |
| Stage html pages report errors and blank canvases (with a snapshot) to the head that posted them | hydra:core | `harness/stage/stage_report.py` |
| `/auth`: renew the Claude login from the chat (sign-in link, pasted code, stuck heads restarted) | hydra:core | `harness/login/`, routed first in `harness/head_lane.py` |
| Media downloads retry network blips (bounded, logged), never leave an empty file, and the failure notice is retried too | hydra:core | `harness/tgapi.py` (`_retry`, `_download`), `harness/head_lane.py` |
| Reload a head: restart its session, same conversation, so new MCP servers / settings load; refused while it works | hydra:core | `harness/head_reload.py`, `reload` on the bridge socket, `ExecReload` in `deploy/harness-head@.service` |
| A stalled connect/TLS handshake to Telegram gives up in 6 s and the poll retries (read limit stays 35 s), so one stuck connection no longer delays every head | hydra:core | `harness/gateway.py` (`api`, `connect_timeout`) |
| A head about to start the wrong Claude Code says so in its topic | hydra:core | `harness/cli_check.py`, ExecStartPre in the head unit |
| Vault: encrypted secrets, `vault:NAME` in the config, write-only add/replace from the stage's Settings | hydra:core | `harness/vault.py`, `/api/vault*` |
| Mail tab: bring-your-own IMAP/SMTP, password from the vault | hydra:plugin | `harness/stage/mail.py`, `/api/mail*` (a new build; the lab's tab frames its own mail service) |
| Hold a done / can't reply once until the head has looked | hydra:plugin | `harness/hooks/recheck.py`, off by default |
| Turn judge: a second model logs slips in finished turns, shadow mode | hydra:plugin | `harness/hooks/turn_judge.py`, `[judge]`, off by default |
| Re-check: fewer false holds, dated proof line per hold | hydra:plugin | `harness/hooks/recheck.py`, `safety/ship_reply_checks.json` |
| Idle sleep: an unused head's session ends to free memory, any message or socket send wakes it (⏰ Waking Head); the idle clock survives restarts; Always-on per head from Settings > Heads | hydra:core | `harness/head_bridge.py` (`HEAD_IDLE_SLEEP_S`, off by default), `harness/head_lane.py`, `/api/heads*` |
| A comment and the forward sent right after it are one turn | hydra:core | `harness/head_lane.py` (`FWD_JOIN_S`, mid-turn while a turn starts) |
| Highlight-to-comment on html stage pages; Send hands the notes to the publishing head | hydra:core | `harness/stage/stage_comments.py`, `/api/comments` |
| A lane head's self-edit probe goes to that lane, not the main head | hydra:core | `head_bridge.lane_env` (HEADSAFE_SOCK / HEADSAFE_EVENTS) |
| Progress pins are never orphaned: a network blip keeps the same card, an unusable card is removed before a fresh one, a failed removal is retried, a stopped watcher still takes its card down | hydra:core | `harness/tg/tg.py` (`progress`, `_remove`, `_orphans`), `harness/tg/bg.py` |
