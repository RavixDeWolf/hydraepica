# HydraEpica

*Pocket command for a many-headed agent.*

**An operations and safety layer for running Claude Code agents unattended, driven from your phone.**

Several always-on Claude Code sessions ("heads") share one agent identity and one memory. Each head owns one
Telegram topic and one job. You talk to them from your phone, approve risky actions with a tap, watch them put
pages, pictures and video on a live phone stage (or a TV), and they hand work to each other through a shared ticket
board.

Reaching Claude Code from a phone is the easy part, and there are good tools for it. This repo is about what you
need once agents run **without you watching**:

- **They can change themselves safely.** `headsafe` snapshots a head before it edits its own code, settings or
  units, restarts it, then types a probe into its REPL. No answer within 20 s, or no `finalize` within a minute,
  and the snapshot goes back automatically and you are told.
- **Anything that gates or alerts is proven before it ships.** `ship_check` refuses a release unless the test suite
  goes red against deliberate mutants, leaves live state byte-identical, runs from the production path, the running
  process is newer than its code, and a real end-to-end proof exists. A green test suite is not enough.
- **Risky actions wait for a human.** Claude Code's permission prompts become Allow / Deny buttons on your phone.
  The hub's `exec` tool never runs destructive patterns, runs read-only commands directly, and needs a confirm for
  everything else.
- **Every action is attributed.** Each MCP call is audited to the head that made it. Every Telegram message, in and
  out, lands in one chat ledger.
- **Nothing fails silently.** Retries, fallbacks and self-heals are logged with the reason. A give-up is loud.

## How a message flows

```mermaid
flowchart LR
  phone["📱 Telegram<br/>(topics = heads)"] -->|getUpdates| gw["gateway.py<br/>single poller · allow-list"]
  gw --> lane["head_lane.py<br/>queue · media · edits · buttons"]
  lane -->|unix socket| bridge["head_bridge.py"]
  bridge -->|types into| repl["Claude Code REPL<br/>(tmux, one per head)"]
  repl -->|hook events| hook["head_hook.py"]
  hook -->|events.jsonl| lane
  hook -->|permission request| lane
  lane -->|Allow / Deny card, answer, files| phone
  repl <-->|MCP| hub["hub/ · tickets · exec · senses<br/>(audited per head)"]
  repl -->|stage.py| stage["stage/ · live phone stage"]
  stage --> phone
  stage -->|cast| tv["📺 screens"]
  bots["product bots"] -->|"/j" relay| lane
```

The head's **output** is read from its own hook events (PreToolUse becomes a live status bubble,
PermissionRequest becomes an Allow / Deny card the hook waits on, Stop carries the final answer), not scraped from
the terminal. The screen is read only for login and trust prompts.

## What's in here

| Path | What it is |
|---|---|
| `harness/gateway.py` | The one process that polls the bot. Users allow-list, routing, buttons, reactions, edits. |
| `harness/head_lane.py` | One lane per head: queue, voice notes (STT), photos/albums, edits, mid-turn messages, replies. |
| `harness/head_bridge.py` | Types prompts into a Claude Code REPL in tmux; one tmux server per head. Optional idle sleep frees an unused head's memory; the next message wakes it. `systemctl --user reload harness-head@<lane>` restarts the session (same conversation) so new MCP servers and settings load. |
| `harness/login/` | `/auth` in your DM renews the host's Claude login when it expires: the bot sends the sign-in link, you paste the code back (it is deleted from the chat, never logged), and heads stuck on the login are restarted. Needs `pexpect`. |
| `harness/hooks/head_hook.py` | Claude Code hook: every event to `events.jsonl`; permission requests wait for your tap. |
| `harness/hooks/fixhint.py` | Optional: when a command fails, the head is shown the fix from your own lessons (`fixhint.py add "error" "fix"`). Strict matching, one hint per failure, nothing until you record a first lesson. |
| `harness/hooks/leakcheck.py` | Demo-safe lanes: a reply or step that would show an IP, a path, a key or a name you list is held, images OCR'd. |
| `harness/hooks/recheck.py` | Optional: holds a "done" with nothing checked, or a "can't" with nothing searched, once per turn. |
| `harness/hooks/turn_judge.py` | Optional: a second model reads some finished turns and logs the slips it finds. Log only. Judged turns go to the endpoint you name. |
| `harness/vault.py` | Encrypted secrets: `set` / `list` (fingerprints) / `run --env`; `vault:NAME` in the config; a write-only form in the stage's Settings. |
| `harness/stage/mail.py` | Optional Mail tab: your own mailbox over IMAP/SMTP, plain text only, confirms on send and delete, every action audited. |
| `harness/hostload.py` | `/ram /vram /storage /load /loadavg` for this machine or any in `[machines]` (Linux, Mac, Windows). |
| `harness/new_lane.py` | Make a new Telegram topic and it gets its own head: folder, settings, unit, first-run dialogs. |
| `harness/jrelay.py` | `/j` to any product bot reaches that product's own head; the answer comes back in that chat. |
| `harness/tg/` | Telegram as a tool for the heads (context, search, forward, pin, buttons, progress), and `handoff.py` (a timer can wake its own head with `--from <name>`). |
| `harness/stage/` | The Mini App stage: cards, images, video, sandboxed HTML, galleries, live camera + push-to-talk, casting. Highlight text on a page to comment; Send hands the notes to the head that made it. |
| `harness/skills/` | Skills each head gets (linked in by `new_lane.py`): stage, telegram, handoff, self-edit, ship-a-gate, smaller-models, memory, web-research, write-a-skill. |
| `harness/render/` | Diagrams, pages and markdown to PNG; voice notes; video contact sheets. |
| `harness/llm.py` | Quick replies outside any head: local OpenAI-compatible endpoint first, hosted router as fallback. |
| `hub/` | Example MCP server: `tickets`, `exec`, `senses`, `memory` and `mail` (off until set up), with a per-head audit log. |
| `safety/headsafe.py` | Self-edit snapshot, liveness probe, finalize-or-revert. |
| `safety/ship_check.py` | The release gate for anything that catches, surfaces or gates. |
| `deploy/` | systemd user units and an MCP config template. |

See [docs/failure-design.md](docs/failure-design.md) for why each safety piece exists and where it stops.

## Set up

Linux with systemd user services, Python 3.12, tmux, ffmpeg and Claude Code. Use an ordinary, non-admin account
made for the harness: the heads run commands as that user.

**1. Claude Code, once by hand.** Run `claude` in a terminal: log in, pick a theme, accept the security note. The
heads can't click through those first-run screens for you.

**2. The bot.** Make one with @BotFather and keep its token. Your own Telegram id comes from @userinfobot.

**3. Install.**

```bash
git clone <this repo> ~/harness && cd ~/harness
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
mkdir -p ~/.config/harness && cp config.example.toml ~/.config/harness/config.toml
#   edit it: your Telegram id in owner_id and [[users]]; delete the sample users you don't need
echo 'HARNESS_BOT_TOKEN=<token from @BotFather>' > ~/.config/harness/secrets.env && chmod 600 ~/.config/harness/secrets.env
mkdir -p ~/heads/main/.claude && cp harness/templates/head_settings.json ~/heads/main/.claude/settings.json
sed 's/{agent}/Atlas/' harness/templates/head_instructions.md > ~/heads/main/CLAUDE.md   # your agent's name
python3 -c 'import sys; sys.path.insert(0, "harness"); import new_lane; new_lane.link_skills(sys.argv[1])' ~/heads/main
mkdir -p ~/.config/systemd/user
cp deploy/*.service ~/.config/systemd/user/ && cp -r 'deploy/harness-head@main.service.d' ~/.config/systemd/user/
sudo loginctl enable-linger "$USER"        # keeps the heads running after you log out
```

Then run `cd ~/heads/main && claude` once, answer **Yes** to trusting the folder, and quit.

**4. Check, then start.**

```bash
.venv/bin/python tools/preflight.py --enable-topics   # token, topics, users, Claude Code, units, lingering
systemctl --user daemon-reload
systemctl --user enable --now harness-gateway harness-stage harness-head@main
```

`preflight` prints one line per check, with what to do about anything that needs fixing. `--enable-topics` turns
on topics in your private chat with the bot through the Bot API, in case BotFather doesn't show that setting.

**5. Talk to it.** Open your chat with the bot and create a topic: each topic gets its own head. A message outside
any topic gets a reply telling you to use one. Heads run in **auto mode** by default (see "Permission mode" below).

### Permission mode

Every head starts in Claude Code's **auto mode**: it uses its tools without stopping to ask you. This is set by
`"defaultMode": "auto"` under `permissions` in each head's `~/heads/<head>/.claude/settings.json` (copied from
`harness/templates/head_settings.json`).

To be asked before risky tools instead:

1. Open `~/heads/<head>/.claude/settings.json` (one per head; change the template too if you want new heads to match).
2. Change `"defaultMode": "auto"` to `"defaultMode": "default"`.
3. Restart that head: `systemctl --user restart harness-head@<head>`.

From then on each permission prompt comes to your phone as Allow / Deny buttons. Other values Claude Code accepts:
`"acceptEdits"` (file edits allowed, other tools ask) and `"plan"` (read-only planning). `tools/preflight.py` only
checks that a mode is set; which one is your choice.

For the phone stage, put an HTTPS reverse proxy in front of `~/.local/state/harness/stage.sock` and set it as the
bot's Mini App URL; keep `/api/push*` reachable from the host only.

### Make it yours, keep it current

- **[Give your agent an identity](docs/identity.md)**: a name, a voice and your own rules, with a full example in
  [`examples/identity-example.md`](examples/identity-example.md). You can ask your agent to do it for you.
- **[Integrations](docs/integrations.md)**: web search, a real browser, Gmail / Calendar / Drive through Claude
  connectors, and your own mail server. Heads can read, search and draft mail; only your tap on Send sends it.
- **[Long-term memory](docs/memory.md)**: notes every head can search. Keyword search works with no setup; add a
  small embeddings model (Ollama on a CPU is enough) and it finds notes by meaning too.
- **[Skills](docs/skills.md)**: what each head knows how to do, and how to teach it something new. Or just say
  "make a skill for X".
- **[Keeping up to date](docs/updating.md)**: `tools/update.py` pulls the new version, shows what changed, checks
  your setup and (with `--apply`) installs and restarts. Or ask your agent: "Update the harness."

## Add-ons

Separate projects that work well with a head. Each installs on its own; nothing here depends on them.

- **[Search Rocket](https://github.com/TLC-AI-Lab/searchrocket)**: search your own notes and chats every way at
  once (keyword, meaning, spelling, neighbours), merge and rerank once, and say plainly when nothing matched.
  A head can call its CLI like any other tool.

## Tests

```bash
.venv/bin/python -m pytest tests/          # 770 tests; every one runs against a throwaway config and state dir
node tests/test_browser_page.js            # the stage page's logic against the real index.html
python3 safety/test_ship_check.py          # ship_check's own suite
```

The router suite refuses, at the socket level, to connect to a live head. That rule was earned the hard way.

## Status

Extracted from a personal lab where it has run daily since October 2026: about thirty heads across product and
infrastructure work, on one home server. The design notes in the code keep their dates and the incidents that
shaped them.

## License

Apache License 2.0. See [LICENSE](LICENSE).
