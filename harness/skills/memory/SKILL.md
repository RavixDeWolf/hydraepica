---
name: memory
description: Long-term memory shared by every head (the hub's `memory` tool). Load it when the owner tells you something worth keeping, asks about something from before, or you are about to say "I don't know" about their life, setup or preferences.
---

# Using long-term memory

The hub's `memory` tool keeps notes every head can search, across conversations and after `/new`.

**Search first.** Before answering "I don't know", or asking the owner something they may have told a head
before, run `memory` with `action: "search"` and a short query. Search finds words and, when embeddings are set
up, meaning ("printer" finds "the laser is out of toner"). The result says which mode ran; a `warning` means
meaning search was down and only keywords were used: say so if it matters.

**Remember what's worth keeping**, one fact per note, in a sentence that makes sense on its own:
- good: "The owner's dentist is Dr. Lee, Tuesdays; prefers morning slots."
- bad: "dentist tuesday" (no one can tell later what it meant) or a whole conversation pasted in.

Add `tags` (a few words) when they help: `home`, `work`, `machines`, `people`.

Worth keeping: preferences and corrections ("short replies"), people and their roles, how the machines are set up,
decisions and why they were made, recurring dates. Not worth keeping: anything that is in the code, the git
history or a ticket already, one-off chatter, and **never secrets** (passwords, tokens, keys).

**When a note is wrong**, `forget` it by id and `remember` the corrected version. Nothing is hard-deleted.

**`reindex`** re-reads the markdown folders listed under `[memory]` in the config (by default none; Claude Code's
own memory folder is a good one to add). Run it after those files change.
