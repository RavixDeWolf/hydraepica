"""Tests for tg/handoff.py: an automation may wake its own lane; a head may not hand a task to itself."""
import _harness_env  # noqa: F401
import _tmpguard  # noqa: F401
import json, os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "harness", "tg"))
import handoff as h  # noqa: E402


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="handoff_test_")
        self._base, h.BASE = h.BASE, self.d               # never the live state dir
        json.dump(["techsup", "research"], open(os.path.join(self.d, "lanes.json"), "w"))
        self._lane = os.environ.get("HEAD_LANE")
        os.environ["HEAD_LANE"] = "research"

    def tearDown(self):
        h.BASE = self._base
        if self._lane is None: os.environ.pop("HEAD_LANE", None)
        else: os.environ["HEAD_LANE"] = self._lane
        shutil.rmtree(self.d, ignore_errors=True)

    def test_head_to_own_thread_refused(self):
        with self.assertRaises(SystemExit):
            h.handoff("research", "x")

    def test_automation_wakes_its_own_lane(self):
        r = h.handoff("research", "3 proposals waiting", automation="nightly-check")
        self.assertEqual(r["from"], "nightly-check")
        job = json.load(open(os.path.join(self.d, "research", "task_spool", r["job"])))
        self.assertEqual(job["from"], "nightly-check")

    def test_automation_cannot_pose_as_a_head(self):
        for bad in ("techsup", "main", "Bad Name", ""):
            with self.assertRaises(SystemExit):
                h.handoff("research", "x", automation=bad)

    def test_cli_from_flag(self):
        h.main(["--to", "research", "--from", "nightly-check", "hello"])
        self.assertEqual(len(os.listdir(os.path.join(self.d, "research", "task_spool"))), 1)


if __name__ == "__main__":
    unittest.main()
