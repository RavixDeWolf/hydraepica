#!/usr/bin/env python3
"""fixhint.py - when a command fails, look the error up in the lessons DB and show the head the fix it finds.

Optional, off until the owner records a first lesson (2026-12-02). The lessons DB is <state_dir>/lessons.db (or
FIXHINT_DB); it does not exist until `fixhint.py add` writes one, so a new install never shows a hint. head_hook.py
calls hint() on a PostToolUseFailure event and passes the text back to the head as additionalContext.

A wrong hint costs the head attention on every failure, so this is deliberately strict:
  - only the ERROR LINES of the failure are matched (lines that say error / failed / denied / not found ...),
  - a pattern matches when its own distinctive words are mostly present in the error (rare-word coverage),
    not when the two texts merely share common words,
  - one hint per failure, the best one; the same pattern is shown at most once per session,
  - no match = no output at all.
After a hint, how the next call of the same tool ended is recorded too (next_ok / next_failed: a rough signal).
Every lookup (hit or miss) is one line in <state>/fixhint.jsonl and one row in the DB's error_log table; a shown
pattern gets last_used_at. The DB is opened read-only for matching. Never raises: a broken lookup is logged and the head carries on.
Switch it off with FIXHINT_OFF=1 or a <state>/fixhint.off file.

  fixhint.py add "error text" "the fix"   record a lesson (creates the DB on first use)
  fixhint.py "error text"                 print the hint (or nothing) for a text, for testing by hand
"""
import json, math, os, re, sqlite3, sys, time



def _default_db():
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # harness/
    import config
    return os.path.join(config.STATE_DIR, "lessons.db")


DB = os.environ.get("FIXHINT_DB") or _default_db()
SCHEMA = ("CREATE TABLE IF NOT EXISTS error_patterns (id INTEGER PRIMARY KEY, error_text TEXT, fix_description TEXT, "
          "source TEXT, success_count INTEGER DEFAULT 1, fail_count INTEGER DEFAULT 0, last_used_at TEXT)",
          "CREATE TABLE IF NOT EXISTS error_log (id INTEGER PRIMARY KEY AUTOINCREMENT, error_text TEXT NOT NULL, "
          "fix_used INTEGER, outcome TEXT CHECK(outcome IN ('success', 'fail', 'unknown')), timestamp TEXT NOT NULL)")
MIN_COVER = 0.60          # share of the pattern's rare-word weight that must be present in the error
MIN_SHARED = 3            # at least this many distinct informative words in common
MAX_HINT_CHARS = 700
ERR_LINE = re.compile(r"error|exception|traceback|failed|failure|fatal|denied|refused|not found|no such|cannot|can't|"
                      r"unable|invalid|unknown|timed out|timeout|unrecognized|missing|not permitted|unreachable|"
                      r"does not exist|doesn't exist|exit code|killed|segmentation|abort", re.I)
STOP = set("the a an and or of to in for on with from by at is are was were be been not no into over via per as it its "
           "this that these those you your we our can could should would will may might must do does did done has have "
           "had if then else when while which what who how why there here all any some one two more most other than too "
           "very just only also but so such use used using run running ran get got set new old see file files line "
           "path num time addr error errors failed failure exit code".split())


def norm(text):
    """Same idea as ErrorLearner._normalize: paths, numbers, times and addresses do not count as words."""
    t = text.lower()
    t = re.sub(r"\d{4}-\d{2}-\d{2}[t ]\d{2}:\d{2}:\d{2}[.\d]*z?", " ", t)
    t = re.sub(r"0x[0-9a-f]+", " ", t)
    t = re.sub(r"(?<![a-z0-9_])/[\w/.\-]+", " ", t)
    return t


def toks(text):
    return {w for w in re.findall(r"[a-z_][a-z0-9_]{2,}", norm(text)) if w not in STOP and not w.isdigit()}


def error_lines(text, max_chars=4000):
    """The lines of a failure that carry the error. If none look like an error, the last 5 non-empty lines."""
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    hit = [l for l in lines if ERR_LINE.search(l)]
    return "\n".join(hit if hit else lines[-5:])[:max_chars]


def load_patterns(db=None):
    """[(id, error_text, fix_description, source, toks)] read-only. Raises sqlite3.Error if the DB is unreadable."""
    c = sqlite3.connect("file:%s?mode=ro" % (db or DB), uri=True, timeout=3)
    try:
        rows = c.execute("SELECT id, error_text, fix_description, source, success_count, fail_count FROM error_patterns").fetchall()
    finally:
        c.close()
    out = []
    for pid, et, fd, src, ok, bad in rows:
        if (bad or 0) > (ok or 0):            # a fix that has failed more than it worked is not offered
            continue
        out.append((pid, et or "", fd or "", src or "", toks(et or "")))
    return out


def idf(patterns):
    n = max(len(patterns), 1)
    df = {}
    for p in patterns:
        for w in p[4]:
            df[w] = df.get(w, 0) + 1
    return {w: math.log((n + 1.0) / (c + 0.5)) for w, c in df.items()}


def best_match(error_text, patterns, seen=()):
    """-> (score, shared_words, pattern) or None. Score = rare-word coverage of the pattern by the error."""
    et = toks(error_lines(error_text))
    if len(et) < MIN_SHARED:
        return None
    w = idf(patterns)
    best = None
    for p in patterns:
        pt = p[4]
        if p[0] in seen:
            continue
        shared = pt & et
        if len(shared) < MIN_SHARED:
            continue
        total = sum(w.get(x, 0.0) for x in pt)
        if total <= 0:
            continue
        cover = sum(w.get(x, 0.0) for x in shared) / total
        # best = highest coverage; on a tie the pattern sharing MORE words (the more specific one), then the older row
        rank = (round(cover, 3), len(shared), -p[0])
        if cover >= MIN_COVER and (best is None or rank > best_rank):
            best, best_rank = (round(cover, 3), sorted(shared), p), rank
    return best


def render(m):
    score, shared, (pid, et, fd, src, _) = m
    fix = re.sub(r"\s+", " ", fd).strip()
    if len(fix) > MAX_HINT_CHARS:
        fix = fix[:MAX_HINT_CHARS].rsplit(" ", 1)[0] + " ..."
    return ("LESSONS DB (automatic check): this failure looks like one met before "
            "(pattern #%d, %s, match %.2f on: %s).\nKnown fix or lesson: %s\n"
            "It is a suggestion from past work, not a verified diagnosis of this failure: check it against the error "
            "before acting. If it was wrong for this case, tell the owner." % (pid, src or "manual", score, ", ".join(shared[:8]), fix))


def _seen_path(state_dir):
    return os.path.join(state_dir, "fixhint_seen.json")


def _load_seen(state_dir, session):
    try:
        j = json.load(open(_seen_path(state_dir)))
        return set(j.get("ids", [])) if j.get("session") == session else set()
    except (OSError, ValueError):
        return set()


def _save_seen(state_dir, session, ids):
    tmp = _seen_path(state_dir) + ".tmp.%d" % os.getpid()
    with open(tmp, "w") as f:
        json.dump({"session": session, "ids": sorted(ids)}, f)
    os.replace(tmp, _seen_path(state_dir))


def _log(state_dir, rec):
    try:
        rec["at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        with open(os.path.join(state_dir, "fixhint.jsonl"), "a") as f:
            f.write(json.dumps(rec) + "\n")
    except OSError:
        pass


def _mark_used(pid, err, db=None):
    """One row in the DB's own error_log for every lookup (pid None = no match); a shown pattern gets last_used_at."""
    try:
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        c = sqlite3.connect(db or DB, timeout=2)
        c.execute("INSERT INTO error_log (error_text, fix_used, outcome, timestamp) VALUES (?, ?, 'unknown', ?)", (err[:2000], pid, now))
        if pid is not None:
            c.execute("UPDATE error_patterns SET last_used_at=? WHERE id=?", (now, pid))
        rid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        c.commit()
        c.close()
        return rid or True
    except sqlite3.Error:
        return False


def _pending_path(state_dir):
    return os.path.join(state_dir, "fixhint_pending.json")


def outcome(d, state_dir, succeeded, db=None):
    """After a hint was shown: record how the NEXT call of the same tool in that session ended (2026-12-02).
    'next_ok' / 'next_failed' is a rough signal, not proof the hint helped. One line in fixhint.jsonl, and the
    hint's error_log row gets success / fail (the only words its CHECK allows; read them as next-call ok / failed). Never raises. -> the outcome written, or None."""
    try:
        pp = _pending_path(state_dir)
        if not os.path.exists(pp):
            return None
        try:
            p = json.load(open(pp))
        except ValueError:
            p = {}
        if p.get("session") != (d.get("session_id") or ""):
            os.remove(pp)                     # the session ended before another call: no outcome to record
            _log(state_dir, {"outcome": "none_session_ended", "pattern": p.get("pattern")})
            return None
        if d.get("tool_name") != p.get("tool"):
            return None                       # wait for the next call of the tool that failed
        res = "next_ok" if succeeded else "next_failed"
        os.remove(pp)
        wrote = False
        if isinstance(p.get("log_id"), int) and not isinstance(p.get("log_id"), bool):
            try:
                c = sqlite3.connect(db or DB, timeout=2)
                c.execute("UPDATE error_log SET outcome=? WHERE id=?", ("success" if succeeded else "fail", p["log_id"]))   # the table's CHECK allows success / fail / unknown
                c.commit()
                c.close()
                wrote = True
            except sqlite3.Error:
                pass
        _log(state_dir, {"outcome": res, "pattern": p.get("pattern"), "tool": p.get("tool"), "db_row_updated": wrote})
        return res
    except Exception as e:
        _log(state_dir, {"outcome_error": "%s: %s" % (type(e).__name__, str(e)[:160])})
        return None


def hint(d, state_dir, db=None):
    """d = the PostToolUseFailure hook input. -> hint text or None. Never raises."""
    try:
        if os.environ.get("FIXHINT_OFF") or os.path.exists(os.path.join(state_dir, "fixhint.off")):
            return None
        if not os.path.exists(db or DB):
            return None                       # no lessons recorded yet: the feature is not in use
        if d.get("is_interrupt"):
            return None                       # the owner pressed stop: not an error to look up
        err = d.get("error")
        if not isinstance(err, str) or not err.strip():
            return None
        session = d.get("session_id") or ""
        outcome(d, state_dir, False, db)      # this failure may be the call that followed an earlier hint
        seen = _load_seen(state_dir, session)
        m = best_match(err, load_patterns(db), seen)
        if not m:
            _mark_used(None, error_lines(err), db)
            _log(state_dir, {"hit": False, "tool": d.get("tool_name"), "error": error_lines(err)[:300]})
            return None
        seen.add(m[2][0])
        _save_seen(state_dir, session, seen)
        used = _mark_used(m[2][0], error_lines(err), db)
        _log(state_dir, {"hit": True, "tool": d.get("tool_name"), "pattern": m[2][0], "score": m[0], "shared": m[1][:10],
                         "marked_used": bool(used), "error": error_lines(err)[:300]})
        with open(_pending_path(state_dir), "w") as f:
            json.dump({"session": session, "pattern": m[2][0], "tool": d.get("tool_name"), "log_id": used}, f)
        return render(m)
    except Exception as e:                    # a lookup must never break the head; say what went wrong
        _log(state_dir, {"hit": False, "lookup_error": "%s: %s" % (type(e).__name__, str(e)[:160])})
        return None


def add(error_text, fix, db=None, source="manual"):
    """Record one lesson; creates the DB on first use. -> the new pattern id."""
    if len(toks(error_text)) < MIN_SHARED:
        raise SystemExit("that error text has too few distinctive words to ever match (need %d)" % MIN_SHARED)
    path = db or DB
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    c = sqlite3.connect(path, timeout=3)
    try:
        for q in SCHEMA:
            c.execute(q)
        cur = c.execute("INSERT INTO error_patterns (error_text, fix_description, source) VALUES (?, ?, ?)",
                        (error_text, fix, source))
        c.commit()
        return cur.lastrowid
    finally:
        c.close()


if __name__ == "__main__":
    if sys.argv[1:2] == ["add"]:
        if len(sys.argv) != 4:
            raise SystemExit('usage: fixhint.py add "error text" "the fix"')
        print(json.dumps({"ok": True, "id": add(sys.argv[2], sys.argv[3]), "db": DB}))
        sys.exit(0)
    text = " ".join(sys.argv[1:]) or sys.stdin.read()
    if not os.path.exists(DB):
        print("(no lessons recorded yet: %s does not exist)" % DB); sys.exit(0)
    m = best_match(text, load_patterns())
    print(render(m) if m else "(no match)")
