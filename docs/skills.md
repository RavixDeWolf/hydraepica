# Skills: teaching your heads new jobs

A skill is a folder with a `SKILL.md` file: a short description of *when* to use it and the steps for *how*. Claude
Code loads a skill only when the conversation needs it, so you can have many without slowing a head down.

## What ships with HydraEpica

| Skill | What it does |
|---|---|
| `stage` | Put pages, charts, documents and video on your phone's stage |
| `telegram` | Buttons, files, pins, progress bars, reading the thread |
| `handoff` | Pass work to the head whose job it is |
| `self-edit` | Change the head itself with automatic undo |
| `ship-a-gate` | Prove a watcher or guard really works before trusting it |
| `smaller-models` | Extra care when running on a smaller model |
| `memory` | Long-term notes every head can search ([docs/memory.md](memory.md)) |
| `web-research` | Look things up, check two sources, report with links and dates |
| `write-a-skill` | Write a new skill (this page, for the head) |

## Make your own

The easy way: tell a head *"make a skill for X"*. It loads `write-a-skill` and does the steps below.

By hand:

1. Make a folder: `harness/skills/<name>/` (all heads) or `~/heads/<head>/.claude/skills/<name>/` (one head).
2. Write `SKILL.md`:
   ```
   ---
   name: <name, same as the folder>
   description: <what it is, and when to load it, in the words you'd actually use>
   ---

   # Title

   Steps, exact commands, what "done" looks like, what never to do.
   ```
3. For a shared skill, link it into each existing head (new heads get it automatically):
   `python3 -c 'import sys; sys.path.insert(0, "harness"); import new_lane; new_lane.link_skills(sys.argv[1])' ~/heads/main`
4. `/new` in the head, ask for the task, and check that it used the skill.

**The description is what matters most.** It is all the head sees until the skill is needed. "Paying bills" loads
less reliably than "Pay the monthly bills. Load when the owner says rent, bills, or payments are due."

Never put a password or key in a skill; store it in the vault (`harness/vault.py set NAME`) and name it.

## Skills from elsewhere

Any Claude Code skill works the same way: copy its folder in. Read a skill before you install it: a skill is
instructions your head will follow, so only install ones from people you trust.
