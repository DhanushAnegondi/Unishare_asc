"""python -I test_state_guard.py  -- runs state_guard.py as a hook process."""
import json, os, subprocess, sys, tempfile, unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state_guard.py")


def run(payload):
    p = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8")
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"] if p.stdout.strip() else None


def transcript(d, ctx, sidechain=False):
    path = os.path.join(d, "t.jsonl")
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps({"type": "user", "message": {"content": "hi"}}) + "\n")
        u = {"input_tokens": 2, "cache_read_input_tokens": ctx - 1002, "cache_creation_input_tokens": 1000, "output_tokens": 50}
        f.write(json.dumps({"type": "assistant", "isSidechain": sidechain, "message": {"usage": u}}) + "\n")
    return path


class StateGuard(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.sid = "test-" + os.path.basename(self.d)

    def post(self, ctx, **extra):
        return run({"hook_event_name": "PostToolUse", "session_id": self.sid, "cwd": self.d, "transcript_path": transcript(self.d, ctx), **extra})

    def test_start_and_compact_inject_ledger_state(self):
        os.makedirs(os.path.join(self.d, "ledger"))
        with open(os.path.join(self.d, "ledger", "STATE.md"), "w", encoding="utf-8") as f:
            f.write("# STATE.md\n## Status\nnext: run the dry-run\n")
        for source in ("startup", "compact"):
            out = run({"hook_event_name": "SessionStart", "source": source, "session_id": self.sid, "cwd": self.d})
            self.assertIn("next: run the dry-run", out)
            self.assertIn("ledger/STATE.md", out)

    def test_ledger_without_state_gets_a_template(self):
        os.makedirs(os.path.join(self.d, "ledger"))
        out = run({"hook_event_name": "SessionStart", "source": "startup", "session_id": self.sid, "cwd": self.d})
        self.assertTrue(os.path.exists(os.path.join(self.d, "ledger", "STATE.md")))
        self.assertIn("## Dead ends", out)

    def test_no_state_no_ledger_is_silent(self):
        self.assertIsNone(run({"hook_event_name": "SessionStart", "source": "startup", "session_id": self.sid, "cwd": self.d}))

    def test_oversized_state_is_cut_under_the_hook_cap(self):
        with open(os.path.join(self.d, "STATE.md"), "w", encoding="utf-8") as f:
            f.write("x" * 20_000)
        out = run({"hook_event_name": "SessionStart", "source": "compact", "session_id": self.sid, "cwd": self.d})
        self.assertLess(len(out), 10_000)
        self.assertIn("over 8 KB", out)

    def test_nudge_at_300k_warn_at_360k_once_each(self):
        self.assertIsNone(self.post(299_000))
        self.assertIn("300K", self.post(310_000))
        self.assertIsNone(self.post(320_000))
        self.assertIn("360K", self.post(365_000))
        self.assertIsNone(self.post(380_000))

    def test_after_compaction_the_nudge_rearms(self):
        self.assertIn("300K", self.post(310_000))
        self.assertIsNone(self.post(120_000))
        self.assertIn("300K", self.post(305_000))

    def test_subagents_are_left_alone(self):
        self.assertIsNone(self.post(370_000, agent_id="abc"))

    def test_bom_and_non_ascii_stdin_as_windows_pipes_it(self):
        os.makedirs(os.path.join(self.d, "ledger"))
        with open(os.path.join(self.d, "ledger", "STATE.md"), "w", encoding="utf-8") as f:
            f.write("next: café → done\n")
        raw = ("﻿" + json.dumps({"hook_event_name": "SessionStart", "source": "compact", "session_id": self.sid, "cwd": self.d, "note": "é"})).encode("utf-8")
        p = subprocess.run([sys.executable, "-I", HOOK], input=raw, capture_output=True)
        self.assertIn("café → done", json.loads(p.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"])

    def test_missing_transcript_never_breaks(self):
        self.assertIsNone(run({"hook_event_name": "PostToolUse", "session_id": self.sid, "cwd": self.d, "transcript_path": os.path.join(self.d, "nope.jsonl")}))


if __name__ == "__main__":
    unittest.main()
