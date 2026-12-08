# Give your agent an identity

Every head reads a `CLAUDE.md` file before each conversation. The main head's file is `~/heads/main/CLAUDE.md`.
Every topic head you create later imports it (its first line is `@~/heads/main/CLAUDE.md`), so **what you write in
the main file applies to every head**. Each topic head adds only what its own topic is for.

The install step made that file from `harness/templates/head_instructions.md` with a placeholder name. It works as
is, but it is generic. This page is how to make it yours.

## What to put in it

1. **A name.** Pick one you like saying. A name the model already knows from books or films (a famous fictional
   assistant, say) comes with a ready-made personality, because the model has read about it. That is a shortcut,
   not a rule.
2. **A voice.** How it talks to you: short or chatty, formal or casual, jokes or none, what it calls you.
3. **Rules.** What it must always do and never do. Keep the template's five rules (ask before anything hard to undo,
   no silent failures, status on tickets, never print a secret, change itself only through `headsafe`) and add your
   own. Each rule should be one line and should say *why*, so the agent can apply it to cases you didn't foresee.
4. **About you.** Your time zone, your working hours, what you do, the words you use for things. The agent can't ask
   about these every time.
5. **About your machines.** Which computer is which, what runs where. A head that knows the layout guesses less.

A full example is in [`examples/identity-example.md`](../examples/identity-example.md). Copy what you like.

## The easy way: ask your agent

You don't have to edit the file by hand. Send this in a topic:

> I want to edit the main CLAUDE.md file to give you an identity and a rule set. Your name is **<name>** and you
> should **<how it should talk and behave>**. Use examples/identity-example.md in the harness repo as a model.
> Keep the five rules that are already there. Show me the new file before you save it.

It will draft the file and put it on your stage for you to read before saving.

## After you change it

Reload the heads so they read the new file, without losing their conversations:

```bash
systemctl --user reload harness-head@main         # and harness-head@<lane> for each topic head
```

Or send `/new` in a topic to start that head fresh.

## Tips

- **Short beats long.** The whole file is read every turn. Rules nobody needs get in the way of rules that matter.
- **When it gets something wrong, add a rule.** One line saying what to do instead, and why.
- **Don't put secrets in it.** The file is plain text; use the vault (`harness/vault.py`) for tokens and passwords.
