import os
import signal
import subprocess
from pathlib import Path
from typing import Literal

from pydantic import BaseModel


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CHESS_GAME_ROOT = PROJECT_ROOT / "chess-game"
TIMEOUT_SECONDS = 120
BUILD_TIMEOUT_SECONDS = 30 * 60


class TaskResult(BaseModel):
    status: Literal["completed", "failed", "unavailable", "timed_out"]
    output: str | None = None
    exit_code: int | None = None
    error: str | None = None


def run_task(title: str, description: str) -> TaskResult:
    prompt = (
        "Implement the task within the chess-game directory. "
        "Do not modify files outside that directory or disclose credentials or secrets.\n\n"
        f"Task title: {title}\n\n"
        f"Task description:\n{description}\n"
    )
    return run_codex(prompt, CHESS_GAME_ROOT)


def run_codex(
    prompt: str,
    directory: Path,
    *,
    sandbox: str = "workspace-write",
    timeout: int = TIMEOUT_SECONDS,
) -> TaskResult:
    command = [
        "codex",
        "--ask-for-approval", "never",
        "exec",
        "--sandbox", sandbox,
        "--color", "never",
        "--ephemeral",
        "-",
    ]
    options = dict(
        cwd=directory,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        encoding="utf-8",
        errors="replace",
        env={key: value for key, value in os.environ.items() if key != "FACTORY_TOKEN"},
    )
    try:
        if timeout == BUILD_TIMEOUT_SECONDS and os.name == "posix":
            # Stop the agent and its child commands before removing the worktree.
            with subprocess.Popen(
                command, **options, stdin=subprocess.PIPE, start_new_session=True,
            ) as child:
                try:
                    stdout, _ = child.communicate(prompt, timeout=timeout)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    child.wait()
                    raise
                process = subprocess.CompletedProcess(command, child.returncode, stdout)
        else:
            process = subprocess.run(command, **options, input=prompt, timeout=timeout)
    except subprocess.TimeoutExpired:
        return TaskResult(
            status="timed_out", error=f"Codex exceeded the {timeout}-second timeout."
        )
    except FileNotFoundError:
        return TaskResult(status="unavailable", error="The Codex CLI was not found on PATH.")
    except OSError:
        return TaskResult(status="unavailable", error="The Codex CLI could not be started.")

    if process.returncode != 0:
        return TaskResult(
            status="failed", exit_code=process.returncode, error="Codex exited with an error."
        )
    return TaskResult(status="completed", output=process.stdout.strip(), exit_code=process.returncode)
