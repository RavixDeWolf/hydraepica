"""memory.py - long-term memory every head can search: notes, plus the markdown files you point it at.

Works with no setup: notes live in STATE_DIR/memory.db and are found by keyword search (SQLite FTS5, ranked by
BM25). Optional: add an embeddings endpoint and search also finds notes by meaning ("the printer" finds "the Brother
laser is out of toner"). Any OpenAI-compatible /v1/embeddings works: Ollama on the same machine (CPU is fine for
a small model such as nomic-embed-text), LM Studio, or a hosted one.

    [memory]
    folders = ["~/.claude/projects"]   # markdown files to index too (Claude Code's own memory lives here)
    embed_url = "http://127.0.0.1:11434/v1/embeddings"
    embed_model = "nomic-embed-text"
    # embed_key_env = "OPENAI_API_KEY"  # only for hosted endpoints

Nothing is ever hard-deleted: `forget` hides a note from search and records who and when. If the embeddings
endpoint is down, search says so in its result and falls back to keywords; it never fails silently.
"""
import glob
import hashlib
import json
import math
import os
import re
import sqlite3
import struct
import time
import urllib.request

import audit

config = audit.config
DB = os.path.join(config.STATE_DIR, "memory.db")
TEXT_MAX = 8000
CHUNK = 1200
SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, text TEXT NOT NULL, tags TEXT DEFAULT '', who TEXT,
  ts REAL, source TEXT DEFAULT 'note', hash TEXT, forgotten_by TEXT, forgotten_ts REAL);
CREATE UNIQUE INDEX IF NOT EXISTS notes_hash ON notes(hash);
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(text, tags, content='notes', content_rowid='id');
CREATE TRIGGER IF NOT EXISTS notes_ai AFTER INSERT ON notes BEGIN
  INSERT INTO notes_fts(rowid, text, tags) VALUES (new.id, new.text, new.tags); END;
CREATE TRIGGER IF NOT EXISTS notes_ad AFTER DELETE ON notes BEGIN
  INSERT INTO notes_fts(notes_fts, rowid, text, tags) VALUES ('delete', old.id, old.text, old.tags); END;
CREATE TABLE IF NOT EXISTS vectors (id INTEGER PRIMARY KEY, model TEXT, vec BLOB);
CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, mtime REAL, ids TEXT);
"""


class MemoryError_(ValueError):
    pass


def settings():
    return config.section("memory") or {}


def _db(path=None):
    c = sqlite3.connect(path or DB, timeout=10)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


def _hash(text, source):
    return hashlib.sha256(f"{source}\0{text}".encode()).hexdigest()


# ---- embeddings (optional) -------------------------------------------------------------------------------------

def embed(texts, s=None, opener=urllib.request.urlopen):
    """-> list of vectors, or None when no endpoint is set. Raises on a configured endpoint that fails."""
    s = settings() if s is None else s
    url, model = s.get("embed_url"), s.get("embed_model")
    if not (url and model):
        return None
    headers = {"Content-Type": "application/json"}
    key = config.secret(s.get("embed_key_env")) if s.get("embed_key_env") else None
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(url, data=json.dumps({"model": model, "input": list(texts)}).encode(), headers=headers)
    with opener(req, timeout=60) as r:
        data = json.load(r)["data"]
    return [d["embedding"] for d in sorted(data, key=lambda d: d.get("index", 0))]


def _pack(v):
    return struct.pack(f"{len(v)}f", *v)


def _unpack(b):
    return struct.unpack(f"{len(b) // 4}f", b)


def _cos(a, b):
    num = sum(x * y for x, y in zip(a, b))
    den = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return num / den if den else 0.0


def _store_vectors(c, ids, texts, s, opener):
    try:
        vecs = embed(texts, s, opener)
    except Exception as e:  # noqa: BLE001 - the note is kept; the gap is reported, and `reindex` fills it later
        return f"saved, but not embedded ({type(e).__name__}); keyword search finds it, reindex adds meaning"
    if vecs:
        model = s.get("embed_model")
        c.executemany("INSERT OR REPLACE INTO vectors(id, model, vec) VALUES (?,?,?)",
                      [(i, model, _pack(v)) for i, v in zip(ids, vecs)])
    return None


# ---- notes -----------------------------------------------------------------------------------------------------

def remember(text, tags="", db=None, s=None, opener=urllib.request.urlopen, source="note"):
    text = (text or "").strip()
    if not text:
        raise MemoryError_("nothing to remember")
    if len(text) > TEXT_MAX:
        raise MemoryError_(f"at most {TEXT_MAX} characters per note; split it")
    s = settings() if s is None else s
    c = _db(db)
    with c:
        h = _hash(text, source)
        row = c.execute("SELECT id, forgotten_ts FROM notes WHERE hash=?", (h,)).fetchone()
        if row and not row["forgotten_ts"]:
            audit.record("memory", "remember", "duplicate", id=row["id"])
            return {"id": row["id"], "duplicate": True}
        if row:                                      # remembered again after being forgotten: bring it back
            c.execute("UPDATE notes SET forgotten_by=NULL, forgotten_ts=NULL, ts=? WHERE id=?", (time.time(), row["id"]))
            nid = row["id"]
        else:
            nid = c.execute("INSERT INTO notes(text, tags, who, ts, source, hash) VALUES (?,?,?,?,?,?)",
                            (text, tags.strip(), audit.identity(), time.time(), source, h)).lastrowid
        warn = _store_vectors(c, [nid], [text], s, opener)
    audit.record("memory", "remember", "ok", id=nid, **({"warning": warn} if warn else {}))
    return {"id": nid, **({"warning": warn} if warn else {})}


def forget(nid, db=None):
    c = _db(db)
    with c:
        n = c.execute("UPDATE notes SET forgotten_by=?, forgotten_ts=? WHERE id=? AND forgotten_ts IS NULL",
                      (audit.identity(), time.time(), int(nid))).rowcount
    if not n:
        raise MemoryError_(f"no note {nid} (or it was already forgotten)")
    audit.record("memory", "forget", "ok", id=int(nid))
    return {"forgotten": int(nid)}


def recent(n=10, db=None):
    rows = _db(db).execute("SELECT id, text, tags, who, ts, source FROM notes WHERE forgotten_ts IS NULL "
                           "AND source='note' ORDER BY ts DESC LIMIT ?", (max(1, min(int(n), 50)),)).fetchall()
    return [_row(r) for r in rows]


def _row(r, score=None):
    d = {"id": r["id"], "text": r["text"], "tags": r["tags"], "who": r["who"],
         "when": time.strftime("%Y-%m-%d %H:%M", time.localtime(r["ts"])), "source": r["source"]}
    if score is not None:
        d["score"] = round(score, 4)
    return d


def _fts_query(q):
    words = re.findall(r"\w+", q.lower())
    return " OR ".join(f'"{w}"' for w in words[:20])


def search(query, n=8, db=None, s=None, opener=urllib.request.urlopen):
    """Keyword (BM25) and, if set up, meaning (embeddings), merged by reciprocal rank. -> {"results", "mode", ...}"""
    q = (query or "").strip()
    if not q:
        raise MemoryError_("search needs words to look for")
    n = max(1, min(int(n), 30))
    s = settings() if s is None else s
    c = _db(db)
    ranks = {}
    fq = _fts_query(q)
    kw = c.execute("SELECT n.id FROM notes_fts f JOIN notes n ON n.id=f.rowid WHERE notes_fts MATCH ? "
                   "AND n.forgotten_ts IS NULL ORDER BY bm25(notes_fts) LIMIT 40", (fq,)).fetchall() if fq else []
    for i, r in enumerate(kw):
        ranks[r["id"]] = ranks.get(r["id"], 0) + 1 / (60 + i)
    mode, warning = "keywords", None
    try:
        qv = embed([q], s, opener)
    except Exception as e:  # noqa: BLE001 - said in the result, never hidden
        qv, warning = None, f"meaning search unavailable ({type(e).__name__}); keyword results only"
    if qv:
        mode = "keywords+meaning"
        model = s.get("embed_model")
        scored = []
        for r in c.execute("SELECT v.id, v.vec FROM vectors v JOIN notes n ON n.id=v.id "
                           "WHERE v.model=? AND n.forgotten_ts IS NULL", (model,)):
            scored.append((_cos(qv[0], _unpack(r["vec"])), r["id"]))
        scored.sort(reverse=True)
        for i, (_sc, nid) in enumerate(scored[:40]):
            ranks[nid] = ranks.get(nid, 0) + 1 / (60 + i)
    top = sorted(ranks.items(), key=lambda kv: -kv[1])[:n]
    rows = {r["id"]: r for r in c.execute(
        f"SELECT * FROM notes WHERE id IN ({','.join('?' * len(top))})", [i for i, _ in top])} if top else {}
    out = {"results": [_row(rows[i], sc) for i, sc in top if i in rows], "mode": mode}
    if warning:
        out["warning"] = warning
    audit.record("memory", "search", "ok", hits=len(out["results"]), mode=mode)
    return out


# ---- markdown folders ------------------------------------------------------------------------------------------

def _chunks(text):
    out, cur = [], ""
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        if cur and len(cur) + len(para) > CHUNK:
            out.append(cur)
            cur = ""
        cur = (cur + "\n\n" + para).strip()
    if cur:
        out.append(cur)
    return [c[:TEXT_MAX] for c in out]


def reindex(db=None, s=None, opener=urllib.request.urlopen):
    """Index *.md under [memory] folders (changed files only), and embed any note still missing a vector."""
    s = settings() if s is None else s
    c = _db(db)
    seen, changed, removed, warn = set(), 0, 0, None
    for folder in s.get("folders") or []:
        for path in glob.glob(os.path.join(os.path.expanduser(folder), "**", "*.md"), recursive=True):
            seen.add(path)
            mtime = os.path.getmtime(path)
            old = c.execute("SELECT mtime, ids FROM files WHERE path=?", (path,)).fetchone()
            if old and old["mtime"] == mtime:
                continue
            with c:
                if old:
                    c.executemany("DELETE FROM notes WHERE id=?", [(i,) for i in json.loads(old["ids"])])
                ids = []
                for ch in _chunks(open(path, errors="replace").read()):
                    h = _hash(ch, path)
                    if c.execute("SELECT 1 FROM notes WHERE hash=?", (h,)).fetchone():
                        continue
                    ids.append(c.execute("INSERT INTO notes(text, tags, who, ts, source, hash) VALUES (?,?,?,?,?,?)",
                                         (ch, "", "file", mtime, path, h)).lastrowid)
                c.execute("INSERT OR REPLACE INTO files(path, mtime, ids) VALUES (?,?,?)", (path, mtime, json.dumps(ids)))
            changed += 1
    for r in c.execute("SELECT path, ids FROM files").fetchall():
        if r["path"] not in seen:                    # the file is gone: its chunks are not memories anymore
            with c:
                c.executemany("DELETE FROM notes WHERE id=?", [(i,) for i in json.loads(r["ids"])])
                c.execute("DELETE FROM files WHERE path=?", (r["path"],))
            removed += 1
    if s.get("embed_url") and s.get("embed_model"):
        todo = c.execute("SELECT n.id, n.text FROM notes n LEFT JOIN vectors v ON v.id=n.id AND v.model=? "
                         "WHERE v.id IS NULL AND n.forgotten_ts IS NULL", (s["embed_model"],)).fetchall()
        for i in range(0, len(todo), 32):
            batch = todo[i:i + 32]
            with c:
                warn = _store_vectors(c, [r["id"] for r in batch], [r["text"] for r in batch], s, opener)
            if warn:
                break
    c.execute("DELETE FROM vectors WHERE id NOT IN (SELECT id FROM notes)")
    c.commit()
    out = {"files_indexed": changed, "files_removed": removed,
           "notes": c.execute("SELECT count(*) FROM notes WHERE forgotten_ts IS NULL").fetchone()[0]}
    if warn:
        out["warning"] = warn.replace("saved, but", "some notes")
    audit.record("memory", "reindex", "ok", **out)
    return out
