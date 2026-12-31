# Changelog

Plain-English notes on every HydraEpica update, newest first. Each entry links to its commit.
`tools/changelog_page.py` builds the web version from this file.

## 2026-12-31

A new add-on list in the README. (commit 220bf18)

- **Search Rocket** is listed as the first add-on: a separate, optional search tool for your own notes and chats.

## 2026-12-13

A fix for the web changelog. (commit ce51f90)

- **Each entry's opening line is back on the changelog page,** with its link to the commit. The page used to show
  only the bullets, so recent entries had no commit link.

## 2026-12-12

A second opinion on finished turns, and a re-check that interrupts less. Both stay off until you turn them on. (commit c6a169c)

- **Turn judge (new, optional).** A second model reads some of your heads' finished turns and logs what it finds: a
  claim nothing checked, a question left unanswered, a step handed to you that the head could have done. On idea
  turns it also writes the best case against the answer. It only writes a log; it never holds or changes a reply.
  Read it with `harness/hooks/turn_judge.py recent`.
- **Know what it sends.** A judged turn goes to the endpoint you choose, command output included. Keys and passwords
  are masked by pattern first, which won't catch everything, so use a local model if your turns must stay home.
- **Know how good it is.** In our own test the best hosted model caught 13 of 27 known slips and wrongly flagged 9 of
  64 clean turns; small local models caught 5 to 7. Treat it as a hint.
- **Re-check holds fewer good replies.** "When you're done" is no longer read as a claim, your own read-only scripts
  count as checking, and looking at a screenshot no longer hides the checks before it.
- **Running the tests from inside a head no longer touches that head.** They used to pick up its live state folder,
  and could clear its waiting mid-turn messages. Now every setting is dropped and the home folder is a throwaway.
  On an older version, run the tests from a plain terminal instead.
- **Guards leave a dated proof line** when they act, so `ship_check` can tell a guard that fired from one that never
  ran. The ship-a-gate skill shows how.

## 2026-12-08 (late)

Privacy cleanup. (commit 8d43d88)

- **Old code comments no longer name the owner or carry the lab's internal ticket numbers.** They were copied in
  with early features; they now say "the owner". Nothing a head does changed, apart from one label: a message
  that arrives mid-turn is now marked `[Owner, mid-turn]`.
- **The privacy scan now blocks both,** so they can't come back.

## 2026-12-08 (night)

More skills, the last item from the beta tester's feedback. (commit dcd46ec)

- **`web-research`:** how a head looks things up: several searches at once, read the pages not the snippets, two
  sources for anything you will act on, dates on everything, answer first and links after. Never follows
  instructions written on a web page, and never puts your private details into a search.
- **`write-a-skill`:** tell a head "make a skill for X" and it writes one the right way: a description in your own
  words so it loads at the right time, exact commands it has tried, what "done" looks like, no secrets.
- **New guide, [docs/skills.md](docs/skills.md):** every skill that ships, how to write your own by hand, and a
  warning to read any skill from elsewhere before installing it.

## 2026-12-08 (evening)

Long-term memory, the fourth item from the beta tester's feedback. (commit 8d616a4)

- **Memory every head can search.** A new hub tool, `memory`: remember a note, search, see recent notes, forget
  one. Keyword search works with no setup. Add a small embeddings model (Ollama's `nomic-embed-text` runs on a CPU)
  and search also finds notes by meaning: tested with a real model, "printer needs ink" found "the laser is out of
  toner". If that model is down, search says so and falls back to keywords.
- **Your markdown notes too.** List folders under `[memory]` (Claude Code's own memory folder is a good one) and
  `reindex` makes them searchable; changed files are re-read and deleted ones drop out.
- **A `memory` skill** tells heads to search before saying they don't know, what is worth remembering, and never to
  store secrets. `docs/memory.md` covers setup.

## 2026-12-08 (later)

Integrations, also asked for by the beta tester. (commit 8b99741)

- **Mail for heads, from your own server.** With `heads = true` under `[mail]`, heads can list, read, search and
  draft mail over IMAP. They can never send by themselves: a draft arrives in your chat with Send and Discard
  buttons, and only your tap sends it, once. A failed send says why and keeps the draft; drafts expire after a day.
- **Integrations guide.** `docs/integrations.md` covers web search, a real browser, Gmail / Calendar / Drive through
  Claude connectors, your own mail server, and adding any other MCP server.

## 2026-12-08

Two guides asked for by the first beta tester. (commit 875ff9d)

- **Give your agent an identity.** `docs/identity.md` explains what goes in the main head's `CLAUDE.md` (a name, a
  voice, your rules, about you, about your machines) and gives a message you can send so the agent writes it for
  you. A full example is in `examples/identity-example.md`.
- **Updating: `tools/update.py`.** Pulls the new version, prints what's new from this changelog, installs new
  packages, compares your installed services with the repo, lists changed head templates and runs the setup check.
  It changes nothing outside the repo unless you add `--apply`, which backs up your old services before installing
  the new ones and then restarts. It stops instead of overwriting files you edited. `docs/updating.md` covers it,
  including how to undo an update.

## 2026-12-07

Fixes from the first outside beta test, a fresh Ubuntu 24.04 machine. Every test passed there, but the services
still needed hand fixes to run. (commit 34ae100)

- **The main head finds its own files.** Its service now keeps the socket and state where the rest of the code
  looks for them. Copy `deploy/harness-head@main.service.d` next to the units (see Set up).
- **The services use the project's own Python.** The gateway and head services now run `.venv`, as the stage
  already did, so the packages you installed are the ones that load.
- **Heads find Claude Code under systemd.** The head service starts Claude Code by its full path.
- **Setup check: `tools/preflight.py`.** It checks the bot token, topics, your user list, Claude Code, the
  services and lingering, and tells you what to fix. `--enable-topics` turns topics on through the Bot API when
  BotFather doesn't show that setting.
- **A clearer message outside a topic.** It now tells you to send your message in a topic, instead of saying
  "no model reachable".
- **Permission mode set explicitly.** Heads run in auto mode; set `"defaultMode": "default"` to be asked first.
- **Fuller setup steps.** The README covers Claude Code's first-run screens, creating the systemd folder,
  lingering and using a non-admin account.

## 2026-12-04

- **Files in late replies arrive as files.** When a head finished a reply after its turn had already ended, a `MEDIA:`
  line came through as plain text. It is now sent as the file, like in a normal reply. (commit f259d49)
- **Progress cards no longer get stuck.** Two background jobs could overwrite each other's progress card, leaving one
  pinned at 97% forever. Each job now has its own card, and a card that someone already removed is no longer retried
  forever. (commit f259d49)
- **A timer can wake its own head.** `handoff.py --to <lane> --from <name>` lets a scheduled job or watcher hand a task
  to the head it belongs to. (commit f259d49)
- **Optional: the fix for a failure you've seen before.** Record a lesson with `fixhint.py add "error" "fix"`. When a
  command fails with a matching error, the head is shown that fix as a suggestion to check, not an order. Matching is
  strict, and nothing happens until you record a first lesson. (commit f259d49)
- **Idle sleep: your own helper programs no longer keep heads awake.** List them in `HEAD_SLEEP_HELPERS`. The bridge
  log now says what kept an idle head awake, so this is easy to spot. (commit f259d49)

## 2026-12-02

- **A stuck connection to Telegram no longer holds up every head.** If connecting to Telegram stalls, the gateway
  gives up after 6 seconds and tries again, instead of waiting up to 35 seconds while every head's messages queue
  behind it. Nothing is lost: a message is only marked handled after it has been handled. (commit 9c0889e)

## 2026-11-26

- **Photos and videos survive network blips.** A download that hits a network hiccup is retried up to 4 times (each
  retry logged) instead of being lost with no message. A failed download no longer leaves an empty file behind, and the
  "couldn't process that" notice is retried too, since it rides the same network that just failed. (commit 4332c18)
- **Reload a head.** `systemctl --user reload harness-head@<lane>` restarts a head's Claude Code session in the same
  conversation, so new MCP servers, settings and CLAUDE.md take effect. It refuses while the head is working unless
  forced. (commit 4332c18)

## 2026-11-23

- **`/auth`: renew the Claude login from the chat.** When the login expires, send `/auth`. The bot sends a sign-in
  link, you sign in on any device and paste the code back. The code is deleted from the chat and never logged, and heads
  that were stuck on the expired login are restarted and told they're back. (commit 7a30a78)

## 2026-11-19

- **New topics no longer answer with a false error.** A message sent in a brand-new topic while its head was still
  being set up (about a minute) got "can't answer right now". It is now told to wait and resend. Found by our first
  outside beta tester. (commit 9d00a96)

## 2026-11-18

- **Progress pins are never orphaned.** A network blip keeps the same progress card instead of leaving a stale pinned
  one, an unusable card is removed before a fresh one is posted, and a watcher that is stopped says so.
  (commit d132d80)
- **HydraEpica is public** on GitHub under Apache-2.0.

## 2026-11-17

- **Idle sleep.** An unused head's session ends to free memory; any message wakes it with the same conversation.
- **A comment and the forward sent right after it are one turn**, not two.
- **Highlight-to-comment** on stage pages: select text, add a note, and Send hands the notes to the head that posted the page.
- **A lane head's self-edit probe goes to that lane**, not the main head. (commit 7d9f81a)

## 2026-11-15

- **Host load commands**: `/ram /vram /storage /load /loadavg` on this machine or any machine in the config (Linux, Mac, Windows). (commit 076b141)
- **Long work stays visible**: still-working lines, long replies delivered in full, a refused reply resent once, and a Try again button after a dropped message. (commit 498584a)
- **Demo-safe leak check**: a reply, image (read with OCR) or step label that would show an IP, a path, a key or a name you list is held back. (commit 195552f)
- **Stage pages report their own errors** (with a snapshot) to the head that posted them. (commit 7a8bd0b)
- **Wrong Claude Code warning**: a head about to start a different `claude` than configured says so in its topic. (commit 2d89582)
- **Encrypted vault** for secrets, with a write-only form in the stage's Settings. (commit 9d6e855)
- **Mail tab** (optional plugin) for your own IMAP/SMTP mailbox. (commit 80fe641)
- **Re-check plugin** (off by default): holds a "done" with nothing checked, or a "can't" with nothing searched, once per turn. (commit 990fecf)

## 2026-11-14

- **Skills for every head**: the stage, Telegram tools, handing work to another head, safe self-edits, shipping a gate,
  and rules for running on smaller models. (commit 786513c)

## 2026-11-12

- **First release**: the gateway, one lane and one Claude Code session per Telegram topic, Allow / Deny buttons for
  permission prompts, the Mini App stage, `headsafe` self-edits with automatic undo, and `ship_check`.
  (commit 134f0c5)
