import os
from hmac import compare_digest
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, StringConstraints

from app.builds import BuildRecord, BuildRequest, BuildSlot
from app.runner import PROJECT_ROOT, TaskResult, run_codex, run_task


app = FastAPI(title="Software Factory Runner")
slot = BuildSlot(Path(os.environ.get("FACTORY_STATE_FILE", PROJECT_ROOT / ".factory/build.json")))


def authorize(authorization: Annotated[str, Header()] = "") -> None:
    token = os.environ.get("FACTORY_TOKEN")
    if token and not compare_digest(authorization.encode(), f"Bearer {token}".encode()):
        raise HTTPException(401, "Invalid runner credentials.")


protected = [Depends(authorize)]


class TaskRequest(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    description: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10_000)
    ]


class RefineRequest(BaseModel):
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200000)]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post(
    "/tasks",
    dependencies=protected,
    response_model=TaskResult,
    responses={
        502: {"model": TaskResult},
        503: {"model": TaskResult},
        504: {"model": TaskResult},
    },
)
def create_task(task: TaskRequest, response: Response) -> TaskResult:
    return respond(run_task(task.title, task.description), response)


@app.post("/refine", response_model=TaskResult, dependencies=protected)
def refine(task: RefineRequest, response: Response) -> TaskResult:
    result = run_codex(task.prompt, PROJECT_ROOT, sandbox="read-only")
    if result.status == "completed" and not result.output:
        result = TaskResult(status="failed", error="Codex returned an empty specification.")
    return respond(result, response)


def respond(result: TaskResult, response: Response) -> TaskResult:
    response.status_code = {
        "completed": 200,
        "failed": 502,
        "unavailable": 503,
        "timed_out": 504,
    }[result.status]
    return result


@app.post("/builds", status_code=202, dependencies=protected)
def start_build(task: BuildRequest) -> BuildRecord:
    remote = os.environ.get("FACTORY_REMOTE")
    if not remote or not os.environ.get("FACTORY_TOKEN"):
        raise HTTPException(503, "Configure FACTORY_REMOTE and FACTORY_TOKEN to enable builds.")
    record = slot.start(task, remote, os.environ.get("FACTORY_BASE", "main"))
    if record is None:
        raise HTTPException(409, "A build or an uncollected result is already in the slot.")
    return record


@app.get("/builds/current", dependencies=protected)
def current_build() -> dict[str, BuildRecord | None]:
    return {"build": slot.current()}


@app.delete("/builds/{build_id}", status_code=204, dependencies=protected)
def acknowledge_build(build_id: str) -> Response:
    if not slot.acknowledge(build_id):
        raise HTTPException(409, "This result cannot be acknowledged.")
    return Response(status_code=204)
