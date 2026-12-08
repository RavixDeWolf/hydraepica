# Long-term memory

Every head can keep and search notes with the hub's `memory` tool. Notes are shared by all heads and survive
`/new`, restarts and updates. The `memory` skill (installed with the other skills) tells heads when to search and
what is worth remembering.

## It works with no setup

Notes are stored in `~/.local/state/harness/memory.db` and found by **keyword search** (SQLite's full-text search,
which ships with Python). Nothing to install.

Try it: tell a head "Remember that the guest Wi-Fi password is on the fridge", then `/new`, then ask "Where's the
guest Wi-Fi password?".

## Search by meaning (optional)

Keyword search needs a shared word. With an **embeddings** model, a head also finds notes by meaning: "printer needs
ink" finds "the laser is out of toner". Any OpenAI-compatible `/v1/embeddings` endpoint works.

**On your own machine, with Ollama** (a small model runs fine on a CPU; a GPU makes it faster):

```bash
ollama pull nomic-embed-text
```

Then add to `~/.config/harness/config.toml`:

```toml
[memory]
embed_url = "http://127.0.0.1:11434/v1/embeddings"
embed_model = "nomic-embed-text"
```

LM Studio works the same way (its server's `/v1/embeddings` URL). A hosted service also works; put its API key in an
environment variable and name it with `embed_key_env = "OPENAI_API_KEY"`.

Restart the hub (or reload the heads, if the hub runs per head) and ask a head to run `memory` `reindex` once, so
notes saved before you turned it on get their meaning added too.

If the embeddings endpoint is down, nothing breaks: a note is still saved, search falls back to keywords, and the
result carries a `warning` saying so. `reindex` fills the gaps later.

## Index your own notes too

Point it at folders of markdown files and they become searchable alongside the notes:

```toml
[memory]
folders = ["~/.claude/projects", "~/notes"]
```

`~/.claude/projects` is where Claude Code keeps its own per-folder memory files. Ask a head to run `memory`
`reindex` after the files change; only changed files are re-read, and deleted files drop out.

## Good to know

- **Nothing is hard-deleted.** `forget` hides a note from search and records which head did it and when.
- **Every call is audited** to the head that made it, in `~/.local/state/harness/hub_audit.jsonl`.
- **No secrets.** The skill tells heads never to store passwords or tokens; use the vault (`harness/vault.py`).
- **Backups:** the whole memory is the one file `memory.db`. Copy it to back it up.
