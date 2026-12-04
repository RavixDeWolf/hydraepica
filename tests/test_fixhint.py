"""Tests for hooks/fixhint.py + its head_hook wiring: temp DB and temp state dir; no real lessons DB is opened."""
import _harness_env  # noqa: F401
import _tmpguard  # noqa: F401
import io, json, os, sqlite3, sys, tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = os.path.join(_HERE, "..", "harness", "hooks")
HOOK = os.path.join(HOOKS, "head_hook.py")
sys.path.insert(0, HOOKS)
import fixhint as F  # noqa: E402
import head_hook as H  # noqa: E402

ROWS = [(1, "sqlite3.OperationalError: database is locked (catalog ingest)", "Open the catalog with timeout=600.", "manual", 1, 0),
        (2, "onnxruntime NOT_IMPLEMENTED ConvInteger node int8 weights", "Shift the ConvInteger weights and zero points to uint8.", "manual", 1, 0),
        (3, "ModuleNotFoundError: No module named 'xyz'", "Check the virtualenv.", "manual", 1, 0),
        (4, "kernel panic watchdog nmi lockup", "A fix that failed more often than it worked.", "manual", 1, 5),
        (5, "timeout", "Too short to match on.", "manual", 1, 0),
        (6, "zfs scrub checksum", "Two of three words must not be enough.", "manual", 1, 0),
        (7, "bluetooth rfkill hci0 firmware dongle pairing bonded profile a2dp sink codec failed", "Three of many words must not be enough.", "manual", 1, 0),
        (30, "database disk image is malformed", "Generic: restore from backup.", "seed", 1, 0),
        (31, "search error: database disk image is malformed (search_index.db)", "Rebuild search_index.db.", "learned", 1, 0),
        (32, "CRM API 500 password authentication failed crm_db", "Original row.", "manual", 1, 0),
        (33, "CRM API 500 password authentication failed crm_db", "Later copy.", "notes", 1, 0)]
ROWS += [(10 + i, "filler lesson number %d about gardens rivers %s" % (i, w), "x", "notes", 1, 0)
         for i, w in enumerate("alpha beta gamma delta epsilon zeta eta theta".split())]


def _setup(t):
    db = os.path.join(t, "p.db"); st = os.path.join(t, "state"); os.makedirs(st)
    c = sqlite3.connect(db)
    for q in F.SCHEMA:
        c.execute(q)
    c.executemany("INSERT INTO error_patterns (id,error_text,fix_description,source,success_count,fail_count) VALUES (?,?,?,?,?,?)", ROWS)
    c.commit(); c.close()
    return db, st


def test_no_db_means_no_hint_and_add_creates_it(monkeypatch):
    t = tempfile.mkdtemp(); db = os.path.join(t, "lessons.db"); st = os.path.join(t, "st"); os.makedirs(st)
    monkeypatch.setattr(F, "DB", db)
    d = {"hook_event_name": "PostToolUseFailure", "tool_name": "Bash", "session_id": "n1",
         "error": "Exit code 1\nsqlite3.OperationalError: database is locked"}
    assert F.hint(dict(d), st) is None and not os.path.exists(db)          # a new install shows nothing, creates nothing
    assert not os.path.exists(os.path.join(st, "fixhint.jsonl"))          # and logs no lookup error on every failure
    pid = F.add("sqlite3.OperationalError: database is locked (catalog ingest)", "Open it with timeout=600.")
    assert pid == 1 and os.path.exists(db)
    assert "timeout=600" in (F.hint(dict(d, session_id="n2"), st) or "")
    try:
        F.add("timeout", "too short"); raised = False
    except SystemExit:
        raised = True
    assert raised                                                          # a lesson that could never match is refused


def test_fixhint_behaviour(monkeypatch):
    t = tempfile.mkdtemp()
    db, st = _setup(t)
    monkeypatch.setattr(F, "DB", db)
    monkeypatch.setenv("FIXHINT_DB", db); monkeypatch.setenv("HEAD_STATE_DIR", st)
    monkeypatch.setattr(H, "D", st)
    failed = []

    def ok(cnd, n):
        if not cnd:
            failed.append(n)

    E1 = "Exit code 1\nTraceback (most recent call last):\n  File \"/home/x/catalog_ingest.py\", line 39\nsqlite3.OperationalError: database is locked\nwhile the captioner writes at night"
    d = {"hook_event_name": "PostToolUseFailure", "tool_name": "Bash", "session_id": "s1", "error": E1}
    h = F.hint(dict(d), st)
    ok(h and "pattern #1" in h and "timeout=600" in h, "a known error gets its fix")
    ok("not a verified diagnosis" in h, "the hint says it is a suggestion")
    ok(F.hint(dict(d), st) is None, "the same pattern is not shown twice in one session")
    ok(F.hint(dict(d, session_id="s2"), st) is not None, "a new session may see it again")
    ok(sqlite3.connect(db).execute("select last_used_at from error_patterns where id=1").fetchone()[0], "a shown pattern is marked used in the DB")
    ok(F.hint(dict(d, session_id="s3", error="Exit code 2\nls: cannot access '/nope': No such file or directory"), st) is None, "an unrelated failure gets nothing")
    ok(F.hint(dict(d, session_id="s3", error="Exit code 1\nthe database of gardens is a file with a line and a path"), st) is None, "shared common words alone are not a match")
    ok(F.hint(dict(d, session_id="s3", error="Exit code 137\nerror: kernel panic watchdog nmi lockup detected"), st) is None, "a fix that failed more than it worked is not offered")
    ok(F.hint(dict(d, session_id="s3", error="Exit code 124\nerror: timeout"), st) is None, "a one-word pattern cannot match")
    ok(F.hint(dict(d, session_id="s3", error="Exit code 1\nerror: zfs checksum mismatch on pool"), st) is None, "two shared words are not enough even at high coverage")
    ok(F.hint(dict(d, session_id="s3", error="Exit code 1\nerror: bluetooth rfkill hci0 blocked"), st) is None, "three shared words out of many are not enough (low coverage)")
    ok(F.hint(dict(d, session_id="s4", is_interrupt=True), st) is None, "an interrupt is not looked up")
    ok(F.hint(dict(d, session_id="s4", error=""), st) is None and F.hint(dict(d, session_id="s4", error=None), st) is None, "no error text, no hint")
    open(os.path.join(st, "fixhint.off"), "w").close()
    ok(F.hint(dict(d, session_id="s5"), st) is None, "fixhint.off switches it off")
    os.remove(os.path.join(st, "fixhint.off"))
    bad_db = os.path.join(t, "broken.db"); open(bad_db, "w").write("not a database")
    ok(F.hint(dict(d, session_id="s6"), st, db=bad_db) is None, "an unreadable DB gives no hint and no exception")
    log = [json.loads(l) for l in open(os.path.join(st, "fixhint.jsonl"))]
    ok(any(r.get("hit") is True and r.get("pattern") == 1 for r in log) and any(r.get("hit") is False and "error" in r for r in log), "hits and misses are both logged")
    ok(any("lookup_error" in r for r in log), "a failed lookup is logged with the reason")
    el = sqlite3.connect(db).execute("select fix_used, error_text from error_log").fetchall()
    ok(any(r[0] == 1 and "database is locked" in r[1] for r in el), "a hit is a row in error_log with the pattern id")
    ok(any(r[0] is None and "cannot access" in r[1] for r in el), "a miss is a row in error_log with no pattern")
    ok("pattern #31" in (F.hint(dict(d, session_id="t1", error="Exit code 1\nsearch error: database disk image is malformed (search_index.db)"), st) or ""), "on equal coverage the more specific pattern wins")
    ok("pattern #30" in (F.hint(dict(d, session_id="t2", error="Exit code 1\nError: database disk image is malformed"), st) or ""), "the generic pattern still answers the generic error")
    ok("pattern #32" in (F.hint(dict(d, session_id="t3", error="Exit code 1\nCRM API 500 - password authentication failed for crm_db"), st) or ""), "between identical rows the older one is shown")
    # outcome of the call after a hint (2026-12-02)
    def last(): return json.loads(open(os.path.join(st, "fixhint.jsonl")).read().splitlines()[-1])
    def oc(lid): return sqlite3.connect(db).execute("select outcome from error_log where id=?", (lid,)).fetchone()[0]
    pend = os.path.join(st, "fixhint_pending.json")
    F.hint(dict(d, session_id="o1"), st); lid = json.load(open(pend))["log_id"]
    ok(isinstance(lid, int) and lid > 0, "a shown hint leaves a pending record with its error_log row")
    ok(F.outcome({"session_id": "o1", "tool_name": "Read"}, st, True) is None and os.path.exists(pend), "another tool's call is not the outcome")
    ok(F.outcome({"session_id": "o1", "tool_name": "Bash"}, st, True) == "next_ok" and not os.path.exists(pend), "the next call succeeding is next_ok, once")
    ok(last().get("outcome") == "next_ok" and last().get("pattern") == 1 and oc(lid) == "success" and last().get("db_row_updated") is True, "next_ok is in the log and on the error_log row")
    ok(F.outcome({"session_id": "o1", "tool_name": "Bash"}, st, True) is None, "no pending hint, no outcome")
    F.hint(dict(d, session_id="o2"), st); lid2 = json.load(open(pend))["log_id"]
    F.hint(dict(d, session_id="o2", error="Exit code 2\nls: cannot access '/nope': No such file or directory"), st)
    ok(any(r.get("outcome") == "next_failed" for r in map(json.loads, open(os.path.join(st, "fixhint.jsonl")))) and oc(lid2) == "fail" and not os.path.exists(pend), "the next call failing is next_failed")
    ok(oc(lid) == "success", "a later outcome does not touch another hint's row")
    F.hint(dict(d, session_id="o3"), st)
    ok(F.outcome({"session_id": "o4", "tool_name": "Bash"}, st, True) is None and not os.path.exists(pend) and last().get("outcome") == "none_session_ended", "a hint from an ended session gets no outcome")
    F.hint(dict(d, session_id="o5"), st); open(pend, "w").write("{broken")
    ok(F.outcome({"session_id": "o5", "tool_name": "Bash"}, st, True) is None and not os.path.exists(pend), "a broken pending file is cleared without an exception")
    F.hint(dict(d, session_id="o7"), st)
    try: bad = F.outcome(None, st, True)
    except Exception: bad = "raised"
    ok(bad is None and "outcome_error" in last(), "a broken outcome call is logged, never raised")
    os.remove(pend)
    import subprocess
    def hook(evd):
        import subprocess
        return subprocess.run([HOOK], input=json.dumps(evd), capture_output=True, text=True, env=dict(os.environ))
    hook(dict(d, session_id="o6"))
    r = hook({"hook_event_name": "PostToolUse", "tool_name": "Bash", "session_id": "o6", "tool_input": {"command": "true"}, "tool_response": {}})
    ok(r.returncode == 0 and last().get("outcome") == "next_ok", "the live hook records the outcome on the next successful call")
    long = "Exit code 1\n" + "noise line without the word\n" * 50 + "onnxruntime.capi.InvalidGraph: NOT_IMPLEMENTED : Could not find an implementation for ConvInteger node with int8 weights\n"
    ok("pattern #2" in (F.hint(dict(d, session_id="s7", error=long), st) or ""), "the error line is found inside long output")
    ok(len(F.render((0.9, ["a"], (9, "e", "word " * 400, "manual", set())))) < F.MAX_HINT_CHARS + 500, "a long fix is cut")
    # ---- wiring in head_hook ----
    H.D = st
    out = io.StringIO(); H.handle(dict(d, session_id="s8"), out=out)
    j = json.loads(out.getvalue())
    ok(j["hookSpecificOutput"]["hookEventName"] == "PostToolUseFailure" and "pattern #1" in j["hookSpecificOutput"]["additionalContext"], "head_hook passes the hint back on PostToolUseFailure")
    out = io.StringIO(); H.handle(dict(d, session_id="s9", error="Exit code 2\nls: cannot access"), out=out)
    ok(out.getvalue() == "", "head_hook writes nothing when there is no match")
    ev = [json.loads(l) for l in open(os.path.join(st, "events.jsonl"))]
    ok(any(e.get("event") == "FixHint" for e in ev) and any(e.get("event") == "PostToolUseFailure" for e in ev), "the event and the hint are in events.jsonl")
    assert not failed, failed
