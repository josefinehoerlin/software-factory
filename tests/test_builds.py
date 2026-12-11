import asyncio
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from app.builds import AgentReport, BuildRecord, BuildRequest, BuildSlot, build, git
from app.runner import TaskResult
from test_api import request


class BuildTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.task = BuildRequest(issue=7, title="Example", specification="Build the example.")

    def test_dispatch_slot_poll_and_acknowledge(self):
        slot = BuildSlot(self.directory / "result.json")
        allow_finish = Event()

        def run(*args):
            allow_finish.wait(5)
            return AgentReport(status="question", message="Which color?")

        env = {"FACTORY_TOKEN": "test-token", "FACTORY_REMOTE": "local"}
        payload = self.task.model_dump()

        def call(method, path, body=None):
            return asyncio.run(request(method, path, body, token="test-token"))

        with patch("app.main.slot", slot), patch("app.builds.build", side_effect=run), patch.dict("os.environ", env):
            status, started = call("POST", "/builds", payload)
            worker = slot.thread
            try:
                self.assertEqual(status, 202)
                self.assertEqual(started["status"], "running")
                self.assertEqual(call("POST", "/builds", payload)[1]["id"], started["id"])
                self.assertEqual(call("POST", "/builds", {**payload, "issue": 8})[0], 409)
                self.assertEqual(call("DELETE", "/builds/" + started["id"])[0], 409)
            finally:
                allow_finish.set()
                if worker:
                    worker.join(5)
            status, polled = call("GET", "/builds/current")
            self.assertEqual(status, 200)
            self.assertEqual(polled["build"]["status"], "question")
            self.assertEqual(polled["build"]["message"], "Which color?")
            self.assertEqual(call("DELETE", "/builds/" + started["id"])[0], 204)
            self.assertEqual(call("GET", "/builds/current"), (200, {"build": None}))

    def test_interrupted_build_is_collected_as_stuck(self):
        path = self.directory / "result.json"
        path.write_text(BuildRecord(id="test", issue=7, status="running").model_dump_json())
        self.assertEqual(BuildSlot(path).current().status, "stuck")

    def initialize_git(self):
        repo = self.directory / "working"
        repo.mkdir()
        remote = self.directory / "remote.git"
        git(repo, "init", "-b", "main")
        git(repo, "init", "--bare", str(remote))
        git(repo, "config", "user.email", "test@example.invalid")
        git(repo, "config", "user.name", "Factory Test")
        (repo / "README.md").write_text("Base\n")
        git(repo, "add", "README.md")
        git(repo, "commit", "-m", "Initial commit")
        git(repo, "remote", "add", "local", str(remote))
        git(repo, "push", "local", "main")
        return repo, remote

    def test_build_publishes_to_local_remote_and_reuses_branch(self):
        repo, remote = self.initialize_git()
        observed = []

        def codex(prompt, directory, *, timeout):
            observed.append((directory, timeout, (directory / "README.md").read_text()))
            with (directory / "README.md").open("a") as file:
                file.write("Built\n")
            return TaskResult(status="completed", output='{"status":"done","message":"Tests passed."}')

        with patch("app.builds.PROJECT_ROOT", repo), patch("app.builds.run_codex", side_effect=codex):
            self.assertEqual(build(self.task, "local", "main").status, "done")
            self.assertEqual(build(self.task, "local", "main").status, "done")
        self.assertEqual([row[2] for row in observed], ["Base\n", "Base\nBuilt\n"])
        self.assertTrue(all(timeout == 1800 and not path.exists() for path, timeout, _ in observed))
        self.assertEqual(git(remote, "show", "issue-7:README.md"), "Base\nBuilt\nBuilt")
        self.assertEqual((repo / "README.md").read_text(), "Base\n")
        self.assertEqual(git(repo, "status", "--porcelain"), "")

    def test_questions_and_timeouts_do_not_publish_a_branch(self):
        repo, remote = self.initialize_git()
        agent_responses = [
            TaskResult(status="completed", output='{"status":"question","message":"Which color?"}'),
            TaskResult(status="timed_out", error="Codex exceeded the 1800-second timeout."),
        ]
        with patch("app.builds.PROJECT_ROOT", repo), patch("app.builds.run_codex", side_effect=agent_responses):
            self.assertEqual(build(self.task, "local", "main").status, "question")
            self.assertEqual(build(self.task, "local", "main").status, "stuck")
        self.assertEqual(git(remote, "for-each-ref", "--format=%(refname)"), "refs/heads/main")

    def test_worker_records_git_failure_without_diagnostics(self):
        slot = BuildSlot(self.directory / "result.json")
        with patch("app.builds.build", side_effect=subprocess.CalledProcessError(1, ["git"], stderr="secret")):
            slot.start(self.task, "local", "main")
            worker = slot.thread
            if worker:
                worker.join(5)
        record = slot.current()
        self.assertEqual(record.status, "stuck")
        self.assertNotIn("secret", record.message)
