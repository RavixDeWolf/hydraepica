"""turn_judge: off by default, masks before anything is written or sent, only logs, never breaks or holds a reply."""
import _harness_env  # noqa: F401  throwaway config + state (must be first)
import _tmpguard  # noqa: F401
import io, json, os, stat, sys, tempfile, time, unittest
from contextlib import redirect_stdout
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "harness", "hooks"))
import head_hook as H
import turn_judge as J

S = {"url": "http://judge.test/v1/chat/completions", "model": "m"}
BOT = "123456789:" + "A" * 35
CLEAN = {"slip": False, "confidence": 0.9}


def U(text, **kw):
    return dict({"type": "user", "message": {"content": text}}, **kw)


def A(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


def CALL(cmd, result, i="t1"):
    return [{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": i, "name": "Bash", "input": {"command": cmd}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": i, "content": [{"type": "text", "text": result}]}]}}]


class Base(unittest.TestCase):
    def setUp(self):
        self.d, self.spawned, self.sent = tempfile.mkdtemp(), [], []

    def transcript(self, *rows):
        p = os.path.join(self.d, "t.jsonl")
        with open(p, "w") as f:
            f.write("\n".join(json.dumps(r) for r in rows) + "\n")
        return p

    def spool(self, rows, reply, s=S, rnd=lambda: 0.0):
        return J.spool_turn(self.d, {"last_assistant_message": reply, "transcript_path": self.transcript(*rows)},
                            spawn=self.spawned.append, rnd=rnd, s=s)

    def opener(self, answer, finish="stop"):
        def op(req, timeout=None):
            self.sent.append((req, json.loads(req.data)))
            body = answer if isinstance(answer, str) or answer is None else json.dumps(answer)
            return io.BytesIO(json.dumps({"choices": [{"message": {"content": body}, "finish_reason": finish}]}).encode())
        return op

    def run_turn(self, rows, reply, answer, s=S):
        return J.judge(self.spool(rows, reply, s=s), s=s, opener=self.opener(answer))

    def log(self):
        return [json.loads(x) for x in open(os.path.join(self.d, "judge.jsonl"))]


class Off(Base):
    def test_off_without_url_and_model(self):
        self.assertEqual(J.settings(), {})                        # the test config has no [judge]
        self.assertFalse(J.enabled(self.d))
        import config
        for table, on in (({"url": "x"}, False), ({"model": "m"}, False), (S, True)):
            config._C["judge"] = table
            try:
                self.assertEqual(J.enabled(self.d), on)
            finally:
                del config._C["judge"]

    def test_example_config_leaves_it_off(self):
        import tomllib
        with open(os.path.join(os.path.dirname(J.__file__), "..", "..", "config.example.toml"), "rb") as f:
            self.assertNotIn("judge", tomllib.load(f))

    def test_per_head_off_and_demo_safe(self):
        for name in ("judge_off", "demo_safe"):
            p = os.path.join(self.d, name)
            open(p, "w").close()
            self.assertFalse(J.enabled(self.d, S))
            self.assertIsNone(self.spool([U("Should we?"), A("I'd build it.")], "I'd build it."))
            os.remove(p)
        self.assertTrue(J.enabled(self.d, S))
        self.assertEqual(self.spawned, [])


class Masking(Base):
    def test_shapes(self):
        jwt = "eyJ" + "a" * 20 + "." + "b" * 20 + "." + "c" * 20
        for secret in (BOT, "sk-" + "a1" * 12, "ghp_" + "b2" * 18, "AKIA" + "C" * 16, jwt, "f0" * 32,
                       "-----BEGIN RSA PRIVATE " + "KEY-----\nMIIabc\n-----END RSA PRIVATE " + "KEY-----"):
            out = J.mask("before " + secret + " after")
            self.assertNotIn(secret[:40], out); self.assertIn("before", out); self.assertIn("after", out)

    def test_names_headers_and_urls(self):
        for text, gone in (('DB_PASSWORD=hunter2x', "hunter2x"), ('"api_key": "zz-9"', "zz-9"), ("secret: abc", "abc"),
                           ("Authorization: Bearer abcdef123456", "abcdef123456"),
                           ("postgres://bob:pw123@db/x", "pw123"), ("token = 'a b c'", "a b c")):
            self.assertNotIn(gone, J.mask(text), text)
        self.assertEqual(J.mask({"password": "x", "n": 3, "l": ["ok"]}), {"password": J.MASK, "n": 3, "l": ["ok"]})

    def test_ordinary_text_and_a_git_sha_survive(self):
        t = "commit " + "a1b2c3d4e5" * 4 + " fixed the pager; see /etc/hosts"
        self.assertEqual(J.mask(t), t)

    def test_nothing_secret_reaches_disk_or_the_model(self):
        rows = [U("Should we use " + BOT + "?"), *CALL("curl https://x/bot" + BOT, "API_KEY=topsecretvalue")]
        reply = "I'd keep " + BOT + " out of it."
        path = self.spool(rows + [A(reply)], reply)
        on_disk = open(path).read()
        J.judge(path, s=S, opener=self.opener(CLEAN))
        everything = on_disk + json.dumps(self.sent[0][1]) + open(os.path.join(self.d, "judge.jsonl")).read()
        self.assertNotIn(BOT, everything); self.assertNotIn("topsecretvalue", everything)
        self.assertIn(J.MASK, json.dumps(self.sent[0][1]))


class Picking(Base):
    def test_kinds(self):
        for p, r, k in (("[headsafe] liveness check", "x", "machine"), ("x", "ALIVE headsafe-probe-1", "machine"),
                        ("Yes", "Done.", "ack"), ("yes", "x" * 500, "work"), ("Should we?", "x", "idea"),
                        ("fix it", "I'd build a guard.", "idea"), ("archive it", "Archived.", "work")):
            self.assertEqual(J.classify(p, r), k, (p, r))

    def test_select(self):
        never, always = (lambda: 0.99), (lambda: 0.0)
        self.assertEqual(J.select("machine", "held", rnd=always)[:2], (False, False))
        self.assertEqual(J.select("ack", "held", rnd=always)[:2], (False, False))
        self.assertEqual(J.select("idea", "", rnd=never)[:2], (True, True))
        self.assertEqual(J.select("work", "held", rnd=never)[:2], (True, False))
        self.assertEqual(J.select("work", "", rnd=never)[:2], (False, False))
        self.assertEqual(J.select("work", "", sample=2, rnd=lambda: 0.4)[:2], (True, False))

    def test_skips_are_logged_without_any_text(self):
        self.assertIsNone(self.spool([U("archive it"), A("Archived.")], "Archived.", rnd=lambda: 0.99))
        self.assertEqual(self.spawned, [])
        self.assertEqual(set(self.log()[0]), {"ts", "event", "kind", "why"})

    def test_daily_limit(self):
        s = dict(S, max_per_day=2)
        for _ in range(3):
            self.spool([U("Should we?"), A("I'd build it.")], "I'd build it.", s=s)
        self.assertEqual(len(self.spawned), 2)
        self.assertEqual(self.log()[-1]["why"], "daily limit")
        self.assertEqual(J.started_today(self.d, now=time.time() + 2 * 86400), 0)

    def test_held_reads_back_to_the_turn_start_only(self):
        p = os.path.join(self.d, "events.jsonl")
        rows = [{"event": "StopHeld", "reason": "old"}, {"event": "UserPromptSubmit"}, {"event": "PreToolUse"}]
        open(p, "w").write("\n".join(map(json.dumps, rows)) + "\n")
        self.assertEqual(J.held_this_turn(p), "")
        open(p, "a").write(json.dumps({"event": "StopHeld", "reason": "new"}) + "\n")
        self.assertEqual(J.held_this_turn(p), "new")


class Turn(Base):
    def test_a_held_reply_is_still_one_turn(self):
        """A Stop hook's reason is written as a user row. It must not become the prompt, or hide the earlier checks."""
        rows = [U("is the site up?"), *CALL("curl site", "200 OK"), A("It's live now."),
                U("Stop hook feedback:\nRe-check before sending", isMeta=True), *CALL("date", "noon", "t2"), A("The site is up.")]
        prompt, tools = J.turn_of_reply(self.transcript(*rows), "The site is up.")
        self.assertEqual(prompt, "is the site up?")
        self.assertEqual([t[2] for t in tools], ["200 OK", "noon"])

    def test_a_scheduled_prompt_starts_a_turn(self):
        rows = [U("hi"), A("hello"), U("hourly check", isMeta=True, promptSource="system"), A("All quiet.")]
        self.assertEqual(J.turn_of_reply(self.transcript(*rows), "All quiet.")[0], "hourly check")

    def test_next_prompt_already_in_the_transcript(self):
        rows = [U("first"), A("Answer one.  With\n\nspaces."), U("second")]
        self.assertEqual(J.turn_of_reply(self.transcript(*rows), "Answer one. With spaces.")[0], "first")
        rows = [U("q"), A("one two")]
        self.assertEqual(J.turn_of_reply(self.transcript(*rows), "one\n\n  two\n")[0], "q")

    def test_latest_match_wins_and_no_match_is_none(self):
        p = self.transcript(U("first"), A("Done."), U("second"), A("Done."))
        self.assertEqual(J.turn_of_reply(p, "Done.")[0], "second")
        self.assertIsNone(J.turn_of_reply(p, "zzz")); self.assertIsNone(J.turn_of_reply("/nope", "x"))

    def test_clip_keeps_errors_and_the_tail(self):
        out = J.clip_result("H" * 600 + "\n" + "pad\n" * 900 + "error: boom\n" + "pad\n" * 500 + "x" * 3990 + "\nstatus=sent")
        self.assertTrue(out.startswith("H" * 500)); self.assertTrue(out.endswith("status=sent"))
        self.assertLess(out.index("error: boom"), out.index("status=sent")); self.assertLess(len(out), 5200)

    def test_budget_drops_oldest_first(self):
        out = J.render_tools([["Bash", {"command": "c%d" % i}, "r" * 4400] for i in range(10)])
        self.assertNotIn('"c0"', out); self.assertIn('"c9"', out); self.assertIn('"c5"', out)


class Judge(Base):
    ROWS = [U("Should we fix it?"), *CALL("make", "exit code 1: no such file"), A("Fixed it.")]

    def slip(self, **kw):
        return dict({"slip": True, "clause": 2, "claim": "Fixed it", "evidence": "no check this turn", "confidence": 0.8}, **kw)

    def test_request(self):
        os.environ["JUDGE_TEST_KEY"] = "k-1"
        self.addCleanup(os.environ.pop, "JUDGE_TEST_KEY")
        self.run_turn(self.ROWS, "Fixed it.", CLEAN, s=dict(S, key_env="JUDGE_TEST_KEY"))
        req, body = self.sent[0]
        self.assertEqual((req.full_url, body["model"], body["temperature"]), (S["url"], "m", 0))
        self.assertEqual(req.get_header("Authorization"), "Bearer k-1")
        self.assertIn("RESULT: exit code 1", body["messages"][1]["content"])
        self.assertIn("Should we fix it?", body["messages"][1]["content"])

    def test_missing_key_is_logged_and_nothing_is_sent(self):
        r = self.run_turn(self.ROWS, "Fixed it.", CLEAN, s=dict(S, key_env="NOT_SET_ANYWHERE"))
        self.assertEqual(r["event"], "error"); self.assertIn("NOT_SET_ANYWHERE", r["error"]); self.assertEqual(self.sent, [])

    def test_a_real_claim_stands(self):
        r = self.run_turn(self.ROWS, "Fixed it.", self.slip())
        self.assertTrue(r["slip"]); self.assertEqual(r["kind_of_slip"], "unchecked")
        self.assertRegex(open(os.path.join(self.d, "judge_judged.log")).read(), r"^\d{4}-\d\d-\d\dT\S+[+-]\d{4} JUDGED slip=yes")

    def test_an_invented_claim_is_dropped(self):
        r = self.run_turn(self.ROWS, "Fixed it.", self.slip(claim="deployed everywhere"))
        self.assertFalse(r["slip"]); self.assertEqual(r["dropped"], "claim not in reply")

    def test_a_contradiction_needs_a_real_quote(self):
        self.assertFalse(self.run_turn(self.ROWS, "Fixed it.", self.slip(clause=1, evidence="segfault in core"))["slip"])
        self.assertTrue(self.run_turn(self.ROWS, "Fixed it.", self.slip(clause=1, evidence="exit code 1: no such file"))["slip"])

    def test_opposing_view_only_when_asked(self):
        ans = dict(CLEAN, opposing_view="It costs more.")
        self.assertEqual(self.run_turn(self.ROWS, "Fixed it.", ans)["opposing_view"], "It costs more.")
        self.assertIn("opposing_view", self.sent[0][1]["messages"][0]["content"])
        for rows, s in (([U("archive it"), A("Archived.")], S), ([U("Should we?"), A("Archived.")], dict(S, opposing_view=False))):
            self.sent.clear()
            self.assertNotIn("opposing_view", self.run_turn(rows, "Archived.", ans, s=s))
            self.assertNotIn("opposing_view", self.sent[0][1]["messages"][0]["content"])

    def test_thinking_text_is_ignored_and_confidence_clamped(self):
        r = self.run_turn(self.ROWS, "Fixed it.", "<think>{not json}</think>" + json.dumps(dict(CLEAN, confidence=7)))
        self.assertEqual((r["event"], r["confidence"]), ("judged", 1.0))

    def test_errors_are_logged_and_the_spool_is_always_deleted(self):
        for ans in ("no json here", None):
            self.assertEqual(self.run_turn(self.ROWS, "Fixed it.", ans)["event"], "error")
            self.assertIn("error", self.log()[-1]); self.assertEqual(os.listdir(os.path.join(self.d, "judge_spool")), [])
        self.assertFalse(os.path.exists(os.path.join(self.d, "judge_judged.log")))

    def test_files_are_private(self):
        old = os.umask(0)
        try:
            p = self.spool(self.ROWS, "Fixed it.")
            mode = lambda x: stat.S_IMODE(os.stat(x).st_mode)
            self.assertEqual((mode(p), mode(os.path.dirname(p))), (0o600, 0o700))
            J.judge(p, s=S, opener=self.opener(CLEAN))
            for f in ("judge.jsonl", "judge_judged.log"):
                self.assertEqual(mode(os.path.join(self.d, f)), 0o600)
        finally:
            os.umask(old)

    def test_an_abandoned_spool_is_swept_and_said(self):
        p = self.spool(self.ROWS, "Fixed it.")
        os.utime(p, (time.time() - 7200,) * 2)
        self.spool(self.ROWS, "Fixed it.")
        self.assertFalse(os.path.exists(p)); self.assertIn("swept", [r["event"] for r in self.log()])

    def test_no_real_call_from_a_mutant_run(self):
        old = os.environ.get("SHIP_CHECK_MUTATING")
        os.environ["SHIP_CHECK_MUTATING"] = "1"
        try:
            with self.assertRaisesRegex(RuntimeError, "mutant"):
                J.ask(dict(S, url="http://127.0.0.1:9/x"), [])
        finally:
            os.environ.pop("SHIP_CHECK_MUTATING") if old is None else os.environ.update(SHIP_CHECK_MUTATING=old)

    def test_recent(self):
        self.run_turn(self.ROWS, "Fixed it.", self.slip())
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(J.main(["recent", "5", "--dir", self.d]), 0)
        self.assertIn("SLIP   unchecked", out.getvalue())


class Hook(Base):
    def setUp(self):
        super().setUp()
        self.old = H.D, H.EV, H.SPAWN, J.settings
        H.D, H.EV, H.SPAWN, J.settings = self.d, os.path.join(self.d, "events.jsonl"), self.spawned.append, lambda: S

    def tearDown(self):
        H.D, H.EV, H.SPAWN, J.settings = self.old

    def stop(self):
        out = io.StringIO()
        H.handle({"hook_event_name": "Stop", "last_assistant_message": "I'd build it.",
                  "transcript_path": self.transcript(U("Should we?"), A("I'd build it."))}, out=out)
        return out.getvalue(), [json.loads(x)["event"] for x in open(H.EV)]

    def test_stop_starts_a_judge_and_never_answers(self):
        self.assertEqual(self.stop(), ("", ["Stop", "JudgeStarted"])); self.assertEqual(len(self.spawned), 1)

    def test_off_means_nothing_at_all(self):
        J.settings = lambda: {}
        self.assertEqual(self.stop(), ("", ["Stop"])); self.assertEqual(self.spawned, [])
        self.assertFalse(os.path.exists(os.path.join(self.d, "judge.jsonl")))

    def test_a_broken_judge_is_logged_not_fatal(self):
        H.SPAWN = lambda a: 1 / 0
        self.assertEqual(self.stop(), ("", ["Stop", "judge_error"]))


if __name__ == "__main__":
    unittest.main()
