# Software Factory

A small software factory for this repository. GitHub Issues hold the tasks, n8n moves them through the workflow, and the local Python runner calls Codex CLI using your existing login. The project the factory builds lives in `chess-game/`.

## Architecture

```mermaid
flowchart LR
    Human["You"] -->|"Write, clarify, approve"| Issues["GitHub Issues"]
    Issues <-->|"Poll, comment, update state labels"| N8N["n8n workflows"]
    N8N -->|"Refine, dispatch, poll result"| Runner["Local FastAPI runner"]
    Runner -->|"Existing CLI login"| Codex["Codex CLI"]
    Human -->|"Basic A: start Codex by hand"| Codex
    Runner -->|"Basic B: publish issue-N branch"| Repo["Git repository"]
    N8N -->|"Basic B: open PR"| PR["GitHub pull request"]
    Human -->|"Review, test, merge, or close"| PR
    PR -->|"Poll PR status"| N8N
```

**Basic A** uses Refine Task, Build Task in manual mode, and Track Pull Requests. **Basic B** switches Build Task to automated mode and adds Collect Results. Both require you to apply the initial `Approved` label. Your explicit `Answer:` comment authorizes resuming an already-approved automated build. You review PRs and decide whether to merge.

## Start the runner

Use Python 3.12 and the Codex CLI already authenticated under the account that will run Uvicorn. Reuse an existing virtual environment when available. Start one Uvicorn worker from the repository root.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
codex --version
read -rsp 'Runner token: ' FACTORY_TOKEN
printf '\n'
export FACTORY_TOKEN
python -m uvicorn app.main:app --workers 1 --host 127.0.0.1 --port 8000
```

Enter a long, random token of your choice. Put the same token into an n8n Header Auth credential as `Authorization: Bearer <token>`. Use `GET http://127.0.0.1:8000/health` as a connectivity check. Docker Desktop uses `host.docker.internal` when calling back to the host. If loopback binding is unreachable from your container, bind the runner to a host interface reachable by n8n and restrict access to your machine and trusted containers.

For Basic B, set `FACTORY_REMOTE` to the Git remote **name** and `FACTORY_BASE` to its target branch before starting Uvicorn. The base defaults to `main`. Use a remote configured to fetch the base and task branches into remote-tracking refs. The runner uses your existing Git authentication and requires write access to task branches. It does its work in a temporary worktree, publishes only to `issue-N`, and uses regular pushes so Git rejects conflicting branch updates. The worker starts from the remote base or the existing remote issue branch. Commit the reviewed factory version to your chosen test repository before using it as a base for factory tasks.

The runner persists its active build or uncollected result in `.factory/build.json`. Set `FACTORY_STATE_FILE` for a separate test environment. Keep the runner on one process per state file. An interrupted build is reported as `stuck` when the service restarts. A question or failed build discards uncommitted changes from that run. A retry receives the specification and issue answers and starts from the remote branch if one exists.

## Specification template

Refine Task's **Decide Refinement or Resume** Code node contains the prompt. It combines the issue text, prior specification, and unprocessed owner feedback and asks Codex to produce:

- **Goal** — what the task should deliver.
- **Context** — why the task matters and relevant dependencies.
- **Constraints** — scope and requirements to preserve.
- **Acceptance Criteria** — observable checks you can use in QA.
- **Open Questions** — decisions that still need your input.

The headings separate the rationale from the checks the builder and reviewer can perform. The issue stays in GitHub as the source of the task. n8n posts each specification as a comment so the original idea and revisions are visible.

## HTTP endpoints

| Method and path | Purpose |
| --- | --- |
| `GET /health` | Check that the runner is reachable. |
| `POST /refine` | Accept `{"prompt":"…"}` and return a specification via a read-only Codex call. |
| `POST /builds` | Accept `issue`, `title`, and `specification`. Return HTTP 202 quickly or HTTP 409 if another issue holds the slot. |
| `GET /builds/current` | Return the one active or completed build, or `{"build":null}`. |
| `DELETE /builds/{id}` | Acknowledge a completed result after applying it in GitHub. |
| `POST /tasks` | Existing synchronous API. Accepts `title` and `description`, runs Codex in `chess-game/` with workspace write access, and returns output or an error. |

When `FACTORY_TOKEN` is set, all routes except health require the bearer token. Automated builds require a configured token and remote. The older synchronous route and refinement use a 120-second CLI timeout. The Basic B agent has a 30-minute CLI timeout. Use the runner only with trusted task input. Keep credentials in the CLI login, Git credential storage, and n8n credentials.

## Import and verify

Follow the [n8n setup and test guide](workflows/README.md). Local tests run without GitHub, n8n, or a Codex login. The Python suite uses temporary local Git repositories and a mocked agent. The Node suite runs the Code node logic against fixtures and checks the workflow exports.

```bash
.venv/bin/python -m unittest discover -s tests -v
node --test tests/test_workflows.js
```

The exam submission also needs at least five real task runs with issue and PR links and a report of up to five pages. Keep evidence of what happened on each run, including failed attempts, questions, test results, and decisions you made in QA. The exam specification remains in the supplied [requirements file](workflows/%20%20%20%20EXAM_REQUIREMENTS.md).
