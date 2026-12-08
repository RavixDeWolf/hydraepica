# Integrations: mail, calendar, the web

A head is a normal Claude Code session, so anything Claude Code can connect to, a head can use. This page covers the
common ones. All of them are off until you set them up.

After adding any of these, reload the heads so they see the new tools (conversations are kept):

```bash
systemctl --user reload harness-head@main      # and harness-head@<lane> for each topic head
```

Check what a head can see by sending `/mcp` in its topic, or asking it "which tools do you have?".

## The web: search and reading pages

Built in. Claude Code can search the web and read pages with no setup. Ask: "look up …", "read this page …".

## A real browser (log in, click, fill in forms, take screenshots)

The Playwright MCP server gives heads a browser they drive themselves. It needs Node.js (`node --version`).

```bash
claude mcp add --scope user playwright -- npx @playwright/mcp@latest --headless
```

`--scope user` makes it available to every head; leave it out and run the command inside one head's folder
(`~/heads/<head>`) to give it to that head only. `--headless` runs the browser without a screen, which is what you
want on a server.

## Gmail, Google Calendar, Google Drive and other hosted services

Use **connectors** from your Claude account; there is nothing to install here.

1. Open <https://claude.ai/customize/connectors> and add the ones you want (Gmail, Google Calendar, Google Drive and
   many others). Each asks you to sign in to that service once.
2. Make sure the heads are signed in to Claude Code with **that same account**: send `/status` in a topic. If it
   shows an API key instead, run `claude` in `~/heads/main`, use `/login` and pick your Claude account.
3. Reload the heads. The connectors appear in `/mcp` next to everything else.

Connectors come with the account, so every head gets them. Whatever a connector can do (send mail, change events)
is allowed by your permission mode; heads run in auto mode by default (see the README, "Permission mode").

## Your own mail server (or any IMAP mailbox)

For mail you host yourself, or any provider that offers IMAP and SMTP (most do; hosted ones usually want an
**app password**, not your normal one). Heads can **list, read, search and draft**. They can **never send** on their
own, whatever the permission mode: a draft arrives in your Telegram chat with **Send** and **Discard** buttons, and
only your tap sends it. A failed send says why and keeps the draft so you can tap Send again. Drafts expire after a
day.

1. Store the mailbox password in the vault, so it is never in a file in plain text:

   ```bash
   .venv/bin/python harness/vault.py set MAIL_PASSWORD
   ```

2. Add this to `~/.config/harness/config.toml`:

   ```toml
   [mail]
   imap_host = "imap.example.com"     # port 993, TLS
   smtp_host = "smtp.example.com"
   smtp_port = 465                    # 465 (TLS) or 587 (STARTTLS)
   user = "me@example.com"
   password = "vault:MAIL_PASSWORD"
   from = "Me <me@example.com>"       # optional
   users = [111111111]                # who may read the Mail tab and tap Send; default: you only
   heads = true                       # let heads use it; leave out to keep it to the stage's Mail tab
   ```

3. Make sure the hub is in the heads' MCP config (`deploy/mcp.json.template`), then restart the gateway (it handles
   the Send button) and reload the heads:

   ```bash
   systemctl --user restart harness-gateway
   systemctl --user reload harness-head@main
   ```

4. Try it: "What's in my inbox?", then "Draft a reply to the newest one saying thanks". The draft should show up in
   your chat with the two buttons.

The same `[mail]` settings also turn on the stage's **Mail tab**, where you can read and send from your phone.
Every action (yours and the heads') is one line in `~/.local/state/harness/stage/mail_audit.jsonl` or
`hub_audit.jsonl`: who, what and which message, never the text.

## Anything else

Any MCP server works: `claude mcp add --scope user <name> -- <command>` for one that runs locally, or
`claude mcp add --scope user --transport http <name> <url>` for a hosted one. Add it, reload the heads, and ask.
