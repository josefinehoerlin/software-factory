# Set up and test the n8n workflows

Basic A uses **Refine Task**, **Build Task** in manual mode, and **Track Pull Requests**. Basic B uses automated mode and adds **Collect Results**. GitHub issue labels carry the state between workflows. You approve the initial specification and decide whether to merge the pull request in both modes.

Use a separate GitHub test repository. Keep the imported workflows inactive and use manual execution to test one at a time. Running the workflows against the test repository can create comments, change labels, and open pull requests. In Basic B, the runner can also publish task branches to the configured test remote.

## 1. Prepare GitHub and n8n credentials

1. In the test repository, create the state labels `Ideas`, `Refining`, `Ready for approval`, `Approved`, `Building`, `Waiting for you`, `Stuck`, `Your QA`, and `Done`. Use the exact spelling and keep one state label per factory issue. Other labels can stay on the issue.
2. In n8n, create or select a **GitHub API** credential with read and write access to issues and pull requests in the test repository. Record the GitHub login associated with that credential. The workflows use it to identify factory comments.
3. Create an n8n **Header Auth** credential for the runner. Set **Name** to `Authorization` and **Value** to `Bearer <your runner token>`. Choose a long random token and use the same value when starting Python. Keep credentials out of workflow exports and source files.

## 2. Start the Python runner

Use Python 3.12 and run these commands from the repository root in Bash. Reuse an existing `.venv` if you have one. The runner uses your existing Codex CLI login, so start it under the account you normally use for Codex.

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

From another terminal, run `curl -fsS http://127.0.0.1:8000/health`. Expect `{"status":"ok"}`. Use `http://127.0.0.1:8000` for n8n running directly on the same host, or `http://host.docker.internal:8000` for Docker Desktop. Verify that n8n can reach `/health` at its configured address. If the container cannot reach a loopback-only server, bind Uvicorn to a host interface reachable by the container and restrict access to your machine and trusted containers.

For Basic A, you can leave `FACTORY_REMOTE` unset. Basic B setup adds a test remote before restarting the runner.

## 3. Import and configure all four workflows

1. In n8n, create a new draft workflow. Choose **Import from File** from the workflow menu and select one export. Repeat in a separate draft for each file.

   | File | Purpose |
   | --- | --- |
   | [Refine Task.json](Refine%20Task.json) | Writes the specification, revises it after owner feedback, and resumes an automated task when the owner answers a question. |
   | [Build Task.json](Build%20Task.json) | Moves an approved task to `Building` and dispatches it to the runner in automated mode. |
   | [Collect Results.json](Collect%20Results.json) | Reads automated build results and opens a PR, asks a question, or records a failure. Used for Basic B. |
   | [Track Pull Requests.json](Track%20Pull%20Requests.json) | Tracks PRs from `issue-N` and updates QA and completion labels. |

2. Open **Factory Settings** in each draft. Set `repository` to `OWNER/REPOSITORY` for the test repository, `ownerLogin` to the person who creates and approves tasks, and `factoryLogin` to the login behind the n8n GitHub credential. The two logins can be the same. Set `runner` to the URL verified in step 2 and `base` to the PR target branch, normally `main`. Leave `mode` as `manual` for Basic A.
3. Open each GitHub HTTP Request node and select the GitHub API credential under **Predefined Credential Type**. Open each runner HTTP Request node and select the Header Auth credential under **Generic Credential Type**. The runner nodes include **Refine with Codex**, **Check Runner Slot**, **Dispatch Build**, **Poll Runner**, and the **Acknowledge** nodes.
4. Save the drafts and leave them inactive. For each test below, click **Execute workflow** and wait for the execution to finish before starting another. Run Collect Results only when testing Basic B.

## 4. Test Basic A

1. Create a test issue from the account in `ownerLogin`. Give it the label `Ideas` and a small task, such as adding a short usage section to the chess project.
2. Execute **Refine Task**. Verify that a specification comment appears and that the issue ends in `Ready for approval`. Comment `Feedback: Include a short example command.` from the owner account and execute it again. Expect a revised specification. Execute once more with no new feedback and verify the comment count stays the same.
3. Review the specification and manually replace `Ready for approval` with `Approved`. Execute **Build Task** and verify the issue moves to `Building`.
4. Create or check out `issue-N` in your test checkout, where `N` is the issue number. Start your authenticated Codex CLI on that branch, give it the approved specification, answer its questions in the session, and run the relevant tests.
5. Review the diff, commit the changes, and publish `issue-N` to the test repository. Open a PR from that branch to the configured base. Include a summary, the test results, and `Closes #N`. Execute **Track Pull Requests** and verify `Your QA`. To test `Done` without merging, close the test issue and execute Track Pull Requests again.

## 5. Test Basic B

1. Finish any manual build first. Verify that your local Git remote and the workflow settings target the same test repository and base branch. Git authentication must allow fetching the repository and pushing task branches. Stop Uvicorn, set the remote's Git **name** and base branch, and restart it with the same runner token and host settings. For example, if you have configured a remote named `factory-test`, run:

   ```bash
   export FACTORY_REMOTE=factory-test
   export FACTORY_BASE=main
   python -m uvicorn app.main:app --workers 1 --host 127.0.0.1 --port 8000
   ```

2. Set `mode` to `automated` in **Build Task** and **Track Pull Requests**. Confirm that **Collect Results** has the same repository and runner settings and both credentials selected.
3. Create a small `Ideas` issue, execute **Refine Task**, review the specification, and manually label it `Approved`. Execute **Build Task**. Expect `Building` and HTTP `202` from **Dispatch Build**. To verify the one-build limit, approve a second issue and execute Build Task again while the first build or its result occupies the slot. The second issue should stay `Approved`.
4. Execute **Collect Results** after the first build finishes. For a successful build, expect one PR from `issue-N` to the configured base and the label `Your QA`. Review the changes and the agent's reported test results. Execute Collect Results again and verify it creates no duplicate PR. You can close the test issue and execute **Track Pull Requests** to verify `Done` without merging.
5. To test questions, use a task that explicitly requires the builder to ask for a decision before implementing it. When the result is a question, run **Collect Results** and verify that it posts the question and sets `Waiting for you`. Reply with a nonempty `Answer:` comment from the owner account. Execute **Refine Task** and verify it restores the existing approval. Execute **Build Task** and check that its dispatch payload includes the answer.
6. To test failure, make sure the runner's slot is empty, then temporarily restart the test runner with a nonexistent `FACTORY_BASE` and keep the remaining settings the same. Dispatch an approved test issue and execute **Collect Results** after the worker finishes. Expect a failure comment and `Stuck`. Restore the correct base before retrying. To retry, manually replace `Stuck` with `Approved` and run Build Task again.
7. To test QA rework, leave the test PR open, post a `Rework:` comment as the owner, and manually replace `Your QA` with `Approved`. Execute Build Task and Collect Results. On success, the existing PR receives the new branch commits and the issue returns to `Your QA`.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| n8n cannot connect to the runner | Check `/health` from the n8n host or container. Verify the host address, bind interface, and port. |
| `POST /refine` returns 404 | Verify that n8n is calling the correct runner and that Uvicorn was started from the updated project. |
| A protected route returns 401 | Ensure the node uses Header Auth and the bearer token matches `FACTORY_TOKEN`. |
| Build dispatch returns 503 | Verify both `FACTORY_TOKEN` and `FACTORY_REMOTE` are set in Uvicorn's environment. |
| A specification or question comment is ignored | Verify `factoryLogin` matches the GitHub account used by n8n and that owner feedback starts with `Feedback:` or `Answer:` as appropriate. |
| A workflow stopped after a GitHub update | Correct the failed step and rerun the workflow. Collect Results checks for an existing PR or result comment before repeating that operation. |
