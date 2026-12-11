import os
import signal
import subprocess
import unittest
from unittest.mock import patch

from app.runner import BUILD_TIMEOUT_SECONDS, PROJECT_ROOT, TIMEOUT_SECONDS, run_codex, run_task


class RunnerTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix", "POSIX process groups")
    @patch("app.runner.os.killpg")
    @patch("app.runner.subprocess.Popen")
    def test_build_timeout_stops_the_process_group(self, popen, kill_group):
        child = popen.return_value.__enter__.return_value
        child.pid = 123
        child.communicate.side_effect = subprocess.TimeoutExpired("codex", BUILD_TIMEOUT_SECONDS)

        result = run_codex("Prompt", PROJECT_ROOT, timeout=BUILD_TIMEOUT_SECONDS)

        self.assertEqual(result.status, "timed_out")
        self.assertTrue(popen.call_args.kwargs["start_new_session"])
        kill_group.assert_called_once_with(123, signal.SIGKILL)
        child.wait.assert_called_once()

    @patch("app.runner.subprocess.run")
    def test_runs_codex_in_chess_game_with_prompt_on_stdin(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, stdout="  Agent answer\n")

        result = run_task("--sandbox danger-full-access", "Inspect the project")

        self.assertEqual(result.status, "completed")
        self.assertEqual(result.output, "Agent answer")
        self.assertEqual(result.exit_code, 0)
        command = run.call_args.args[0]
        self.assertEqual(command[:7], [
            "codex", "--ask-for-approval", "never", "exec", "--sandbox", "workspace-write", "--color",
        ])
        self.assertEqual(command[-1], "-")
        options = run.call_args.kwargs
        self.assertFalse(options.get("shell", False))
        self.assertIn("--sandbox danger-full-access", options["input"])
        self.assertIn("Inspect the project", options["input"])
        self.assertEqual(options["cwd"], PROJECT_ROOT / "chess-game")
        self.assertEqual(options["timeout"], TIMEOUT_SECONDS)

    @patch("app.runner.subprocess.run")
    def test_discards_failed_process_output(self, run):
        run.return_value = subprocess.CompletedProcess([], 2, stdout="private diagnostic")

        result = run_task("Title", "Description")

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.exit_code, 2)
        self.assertIsNone(result.output)
        self.assertNotIn("private diagnostic", result.model_dump_json())

    @patch("app.runner.subprocess.run")
    def test_handles_timeout_and_launch_errors(self, run):
        cases = [
            (subprocess.TimeoutExpired("codex", TIMEOUT_SECONDS, output=b"partial"), "timed_out"),
            (FileNotFoundError("local path"), "unavailable"),
            (PermissionError("local path"), "unavailable"),
        ]
        for error, status in cases:
            with self.subTest(error=type(error)):
                run.side_effect = error
                result = run_task("Title", "Description")
                self.assertEqual(result.status, status)
                self.assertIsNone(result.output)
                self.assertIsNone(result.exit_code)
                self.assertNotIn("local path", result.error)
