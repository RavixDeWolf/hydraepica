# Features

Everything HydraEpica does, grouped by what you'd use it for. Each item says when it was added; the
[changelog](CHANGELOG.md) has the detail. `tools/features_page.py` builds
the web version from this file.

## Talking to heads

- **One head per topic** (2026-11-12): every Telegram topic gets its own Claude Code session, folder and memory of the conversation.
- **New topic, new head** (2026-11-12): make a topic and its head is set up for you; a message sent while it is still starting is told to wait (2026-11-19).
- **Voice notes, photos, albums and files** (2026-11-12): voice is transcribed (you see what was heard right away), media is saved and handed to the head.
- **Replies, forwards and edits** (2026-11-12): a reply carries the message it answers, a forward says where it came from, an edit reaches the head.
- **A comment and the forward after it are one turn** (2026-11-17), not two.
- **Long work stays visible** (2026-11-15): still-working lines, progress pins that are never orphaned (2026-11-18), long replies delivered in full, and a Try again button after a dropped message.
- **Hand work to another head** (2026-11-14) with `handoff.py`; a timer or watcher can wake its own head (2026-12-04).
- **`/j` from any product bot** (2026-11-12) reaches that product's own head; the answer comes back in that chat.

## Telegram, used fully

- **Status on your message** (2026-11-12): your message gets 👀 when queued, ✍ while the head works, 🙏 when it needs your tap, then 👍 or 👎; 👌 means it joined the turn already running.
- **Typing indicator that fits the work** (2026-11-12): "typing", "sending photo" or "sending video", depending on what the head is doing.
- **Your reactions are feedback** (2026-11-12): react to an answer and the head hears it next turn, without starting a turn.
- **Delete it in time and it never arrives** (2026-11-12): a queued message you delete is dropped before the head sees it.
- **Rich replies** (2026-11-12): Claude's markdown becomes Telegram formatting (bold, code, links, lists, tables); long answers are split cleanly, never inside a code block.
- **Commands** (2026-11-12): `/stop`, `/new`, `/status`, `/model`, `/usage`, `/thoughts` (what it was thinking) and `/show` (the last answer as a picture).
- **Buttons, polls, pins and stickers** (2026-11-12): a head can ask with tap-able buttons and hears your tap as a turn.
- **Files and round videos back to you** (2026-11-12): a head attaches a file with a `MEDIA:` line, or sends photos, voice, video and round video notes; a late reply sends its files too (2026-12-04).
- **Chat history as a tool** (2026-11-12): every message in and out is recorded, so a head can look up context, search, forward, copy, edit or delete its own messages.

## Staying in control

- **Allow / Deny buttons** (2026-11-12): every permission prompt comes to your phone and waits for your tap.
- **Auto mode by default** (2026-12-07): heads use their tools without asking; switch to `"default"` in the head's settings to get Allow / Deny on every risky tool (README, "Permission mode").
- **Owner-only** (2026-11-12): the bot answers only the people in its allow-list.
- **Demo-safe leak check** (2026-11-15): a reply, image (read with OCR) or step label that would show an IP, a path, a key or a name you list is held back.
- **Encrypted vault** (2026-11-15): secrets are stored encrypted and shown only as fingerprints, with a write-only form in the stage's Settings.
- **`/auth`** (2026-11-23): renew the Claude login from the chat; the code you paste is deleted and never logged.
- **Wrong Claude Code warning** (2026-11-15): a head about to start a different `claude` than configured says so.
- **`ship_check`** (2026-11-12): the release gate for anything that catches, surfaces or gates; a green test suite alone does not pass it.

## Keeping it running

- **Idle sleep** (2026-11-17, off by default): an unused head's session ends to free memory; any message wakes it with the same conversation. Your own helper programs can be ignored, and the log says what kept a head awake (2026-12-04).
- **Reload a head** (2026-11-26) so new MCP servers, settings and CLAUDE.md take effect, without losing the conversation.
- **Safe self-edits** (2026-11-12): `headsafe` snapshots before a head changes itself and undoes the change if the head stops answering.
- **Network blips are retried** (2026-11-26): photo and video downloads, and the notice when one fails, are retried and logged.
- **A stalled connection fails fast** (2026-12-02): the gateway gives up on a stuck connection to Telegram in 6 seconds and retries, so no head waits on it.
- **Host load commands** (2026-11-15): `/ram /vram /storage /load /loadavg` for this machine or any in the config (Linux, Mac, Windows).

## The stage

- **A Mini App stage** (2026-11-12): heads put cards, images, video, galleries and sandboxed pages on your phone, with live camera, push-to-talk and casting to a TV.
- **Highlight to comment** (2026-11-17): select text on a page, add a note, and Send hands the notes to the head that posted it.
- **Pages report their own errors** (2026-11-15), with a snapshot, to the head that posted them.
- **Skills for every head** (2026-11-14): the stage, Telegram tools, handoff, self-edit, shipping a gate, and smaller models.

## Optional plugins

- **Mail tab** (2026-11-15): your own mailbox over IMAP/SMTP, plain text only, confirms before sending or deleting.
- **Long-term memory** (2026-12-08): notes every head can search; keywords with no setup, meaning with a small embeddings model (docs/memory.md).
- **More skills** (2026-12-08): `web-research` (two sources, dates, answer first) and `write-a-skill` ("make a skill for X"); guide in docs/skills.md.
- **Mail for heads** (2026-12-08, off by default): heads read, search and draft mail from your own server; only your tap on Send sends it (docs/integrations.md).
- **Fix hints** (2026-12-04, off until you add a lesson): when a command fails like one you've seen before, the head is shown the fix you recorded.
- **Re-check** (2026-11-15, off by default): holds a "done" with nothing checked, or a "can't" with nothing searched, once per turn.
- **Turn judge** (2026-12-12, off by default): a second model reads some finished turns and logs unchecked claims, missed questions and, on idea turns, the best case against the answer. Log only: it never holds or changes a reply.

## Setting up

- **Setup check** (2026-12-07): `tools/preflight.py` checks the token, topics, users, Claude Code, services and lingering on a new machine, and can turn topics on.
- **Updates** (2026-12-08): `tools/update.py` pulls, shows what's new, checks and (with `--apply`) installs and restarts; your edits are never overwritten (docs/updating.md).
- **An identity guide** (2026-12-08): name, voice and rules for your agent, with a full example (docs/identity.md).
