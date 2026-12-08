---
name: write-a-skill
description: How to write a new skill for the heads (a SKILL.md folder). Load it when the owner asks you to "make a skill", "teach the heads to X", or when you notice you keep explaining the same procedure every conversation.
---

# Writing a skill

A skill is a folder with one `SKILL.md`. Claude Code reads only the `description` line until the skill is
relevant, then loads the whole file. So the description decides *when* it loads and the body decides *what happens*.

## Where it goes
- **Every head:** `~/harness/harness/skills/<name>/SKILL.md`, then link it into each head folder:
  `python3 -c 'import sys; sys.path.insert(0, "harness"); import new_lane; new_lane.link_skills(sys.argv[1])' ~/heads/<head>`
  (existing links are kept; run it once per head). New heads made by `new_lane.py` get it automatically.
- **One head only:** `~/heads/<head>/.claude/skills/<name>/SKILL.md`. A head's own skill wins over a shared one
  with the same name.
- Folder name: lowercase words with dashes. It must equal the `name:` line.

## The shape
```
---
name: pay-bills
description: <what it is> + <when to load it, in the owner's own words>. One or two sentences.
---

# Paying the monthly bills

<the procedure: numbered steps, the exact commands, what "done" looks like, what never to do>
```

## Rules that make a skill work
1. **The description names the trigger,** in words the owner actually says ("pay the bills", "rent is due"), not
   only what the skill is. A skill whose description never matches is never loaded.
2. **Exact commands, not ideas.** Paths, flags and file names that really exist. Try every command once before
   saving the skill.
3. **Say what done looks like** and how to check it (a file exists, a page loads, a message arrived).
4. **Say what never to do** (spend money without asking, delete, message strangers).
5. **No secrets in a skill.** Keep them in the harness secret store and name the entry, never the value.
6. **Short.** Under about 150 lines. Put long reference material in a second file in the same folder and say when
   to read it.

## After writing it
- Tell the owner the skill's name and the sentence that will trigger it.
- Start a fresh conversation (`/new`) and ask for the task the way the owner would; check that it loaded.
