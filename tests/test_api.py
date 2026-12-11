import asyncio
import json
import unittest
from unittest.mock import patch

from app.main import app
from app.runner import TaskResult


async def request(method, path, payload=None, token=None):
    """Call the ASGI app directly so tests need no HTTP client dependency."""
    messages = []
    body = json.dumps(payload).encode() if payload is not None else b""
    headers = [(b"content-type", b"application/json")]
    if token:
        headers.append((b"authorization", f"Bearer {token}".encode()))

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        messages.append(message)

    await app(
        {
            "type": "http",
            "method": method,
            "path": path,
            "query_string": b"",
            "headers": headers,
        },
        receive,
        send,
    )
    response = messages[1]["body"]
    return messages[0]["status"], json.loads(response) if response else None


class ApiTests(unittest.TestCase):
    def test_health(self):
        self.assertEqual(asyncio.run(request("GET", "/health")), (200, {"status": "ok"}))

    @patch.dict("os.environ", {"FACTORY_TOKEN": "test-token"})
    @patch("app.main.run_codex")
    def test_refine_requires_configured_token_and_runs_read_only(self, codex):
        codex.return_value = TaskResult(status="completed", output="## Goal", exit_code=0)
        payload = {"prompt": " Write a specification. "}
        self.assertEqual(asyncio.run(request("POST", "/refine", payload))[0], 401)
        status, data = asyncio.run(request("POST", "/refine", payload, token="test-token"))
        self.assertEqual((status, data["output"]), (200, "## Goal"))
        self.assertEqual(codex.call_args.args[0], "Write a specification.")
        self.assertEqual(codex.call_args.kwargs, {"sandbox": "read-only"})
        self.assertEqual(asyncio.run(request("POST", "/refine", {}, token="test-token"))[0], 422)
        codex.assert_called_once()

    @patch("app.main.run_task")
    def test_returns_agent_output_and_trims_input(self, run_task):
        run_task.return_value = TaskResult(status="completed", output="Summary", exit_code=0)

        status, body = asyncio.run(request(
            "POST", "/tasks", {"title": " Review ", "description": " Read the README. "},
        ))

        self.assertEqual(status, 200)
        self.assertEqual(body, {
            "status": "completed", "output": "Summary", "exit_code": 0, "error": None,
        })
        run_task.assert_called_once_with("Review", "Read the README.")

    @patch("app.main.run_task")
    def test_rejects_invalid_input_before_running_codex(self, run_task):
        cases = [
            {},
            {"title": "   ", "description": "Read"},
            {"title": "Review", "description": "   "},
            {"title": 123, "description": "Read"},
            {"title": "a" * 201, "description": "Read"},
            {"title": "Review", "description": "a" * 10_001},
        ]
        for payload in cases:
            with self.subTest(fields=list(payload)):
                status, _ = asyncio.run(request("POST", "/tasks", payload))
                self.assertEqual(status, 422)
        run_task.assert_not_called()

    @patch("app.main.run_task")
    def test_maps_runner_errors_to_http_statuses(self, run_task):
        for result_status, http_status in [
            ("failed", 502), ("unavailable", 503), ("timed_out", 504),
        ]:
            with self.subTest(status=result_status):
                run_task.return_value = TaskResult(status=result_status, error="Error")
                status, body = asyncio.run(request(
                    "POST", "/tasks", {"title": "Review", "description": "Read"},
                ))
                self.assertEqual(status, http_status)
                self.assertEqual(body["status"], result_status)
                self.assertEqual(body["error"], "Error")
