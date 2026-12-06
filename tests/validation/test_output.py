"""Console output, private logs, bounded tails, locking and interruption."""

import fcntl
import io
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import unittest

from fixtures import ROOT, ValidationFixture

sys.path.insert(0, str(ROOT / "scripts"))
from validation import output  # noqa: E402


class OutputUnitTests(unittest.TestCase):
    def test_long_lines_are_truncated_with_a_pointer_to_the_log(self):
        text = output.truncate("y" * 5000)
        self.assertLess(len(text), output.LINE_LIMIT + 100)
        self.assertIn("more characters in the log", text)
        self.assertEqual(output.truncate("short\n"), "short")

    def test_tail_is_capped_and_huge_single_line_is_bounded(self):
        stream = io.StringIO(
            "".join(f"line {i}\n" for i in range(500)) + "z" * 3_000_000 + "\n"
        )
        recorder = output.StageRecorder("s", Path("/log"), verbose=False)
        log = io.StringIO()
        recorder.consume(stream, log)
        self.assertEqual(len(recorder.tail), output.TAIL_LINES)
        self.assertTrue(
            all(len(line) < output.LINE_LIMIT + 100 for line in recorder.tail)
        )
        self.assertEqual(len(log.getvalue()), len(stream.getvalue()))
        self.assertIn("/log", recorder.failure_report())

    def test_negative_evidence_is_found_across_chunk_boundaries(self):
        evidence = output.Evidence()
        marker = output.NEGATIVE_MARKER
        evidence.feed("prefix " + marker[:10])
        self.assertFalse(evidence.marker)
        evidence.feed(marker[10:] + "\n/nix/store/" + "b" * 32 + "-nixos-opt-pgo")
        self.assertTrue(evidence.marker)
        self.assertFalse(evidence.fixture)
        evidence.feed("-fixture\n")
        self.assertTrue(evidence.fixture)

    def test_fixture_name_cut_off_by_a_chunk_end_is_not_complete(self):
        evidence = output.Evidence()
        name = "/nix/store/" + "c" * 32 + "-nixos-opt-pgo-fixture"
        evidence.feed(output.NEGATIVE_MARKER + "\n" + name)
        evidence.feed("-different-name\n")
        evidence.close()
        self.assertTrue(evidence.marker)
        self.assertFalse(evidence.fixture)

    def test_fixture_name_is_complete_at_a_delimiter_or_the_end_of_the_stream(self):
        name = "/nix/store/" + "d" * 32 + "-nixos-opt-pgo-fixture"
        delimited = output.Evidence()
        delimited.feed(name)
        delimited.feed("\n")
        self.assertTrue(delimited.fixture)
        ended = output.Evidence()
        ended.feed(name)
        self.assertFalse(ended.fixture)
        ended.close()
        self.assertTrue(ended.fixture)

    def test_recorder_closes_the_evidence_stream(self):
        name = "/nix/store/" + "e" * 32 + "-nixos-opt-pgo-fixture"
        recorder = output.StageRecorder("s", Path("/log"), verbose=False, evidence=True)
        recorder.consume(
            io.StringIO(output.NEGATIVE_MARKER + "\n" + name), io.StringIO()
        )
        self.assertTrue(recorder.evidence.fixture)


class RunnerOutputTests(ValidationFixture):
    def test_default_output_is_concise_and_verbose_streams(self):
        self.env["NOISY_LINES"] = "50"
        quiet = self.validate("fast")
        self.assertNotIn("noise line 3", quiet.stdout)
        self.assertIn("[stage] fast: PASS", quiet.stdout)
        loud = self.validate("--verbose", "fast")
        self.assertIn("noise line 3", loud.stdout)
        logs = list((self.root / ".git/local-validation/logs").rglob("fast.log"))
        self.assertTrue(logs)
        self.assertIn("noise line 49", logs[-1].read_text())

    def test_failure_prints_a_bounded_tail_and_the_log_location(self):
        self.env.update(FAIL_STAGE="yes", NOISY_LINES="400", HUGE_LINE="200000")
        result = self.validate("fast", ok=False)
        report = result.stderr.splitlines()
        self.assertLess(len(report), output.TAIL_LINES + 6)
        self.assertTrue(
            all(len(line) < output.LINE_LIMIT + 120 for line in report), "tail line cap"
        )
        self.assertIn("full log:", result.stderr)
        self.assertNotIn("noise line 0", result.stderr)

    def test_negative_proof_survives_output_beyond_the_tail(self):
        self.env.update(NOISY_LINES="2000", HUGE_LINE="300000")
        self.validate("all")
        self.validate("require-receipt", "all", self.sha)

    def test_concurrent_validation_of_the_same_commit_fails_closed(self):
        lock_dir = self.root / ".git/local-validation/locks"
        lock_dir.mkdir(parents=True)
        with (lock_dir / f"{self.sha}-full.lock").open("w") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            result = self.validate("full", ok=False)
        self.assertIn("already running", result.stderr + result.stdout)
        self.assertFalse(self.receipt("full").exists())

    def test_admission_fails_closed_while_a_qualification_holds_the_lock(self):
        self.validate("full")
        self.validate("require-receipt", "full", self.sha)
        lock_dir = self.root / ".git/local-validation/locks"
        with (lock_dir / f"{self.sha}-full.lock").open("w") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            blocked = self.validate("require-receipt", "full", self.sha, ok=False)
            self.assertTrue(self.receipt("full").exists())
        self.assertIn("in progress", blocked.stderr + blocked.stdout)
        self.validate("require-receipt", "full", self.sha)

    def test_qualification_verifies_its_own_receipt_while_holding_the_lock(self):
        result = self.validate("full")
        self.assertIn("PASS receipt", result.stdout)

    def test_termination_stops_the_owned_stage_and_leaves_no_receipt(self):
        self.env["SLEEP_STAGE"] = "60"
        env = dict(self.env, NIXOSCONF_VALIDATOR_REV=self.sha)
        process = subprocess.Popen(
            [sys.executable, "-m", "validation", "full"],
            cwd=self.root,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        pid_file = self.root / ".git/child.pid"
        deadline = time.monotonic() + 30
        while not pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        child = int(pid_file.read_text())
        process.send_signal(signal.SIGTERM)
        process.communicate(timeout=60)
        self.assertNotEqual(process.returncode, 0)
        time.sleep(0.5)
        with self.assertRaises(ProcessLookupError):
            os.kill(child, 0)
        self.assertFalse(self.receipt("full").exists())


if __name__ == "__main__":
    unittest.main()
