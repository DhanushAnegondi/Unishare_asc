---
name: project-cleanup
description: "Stop Docker or remove what a finished project left (containers, volumes, dependency folders); never deletes source. Use when the project is done or the user asks to clean up."
---
# Project cleanup

Script: `${CLAUDE_SKILL_DIR}/scripts/cleanup.js` (Node, no packages).

## Rules

After any Docker step
1. Once the step's output is captured, run `node "${CLAUDE_SKILL_DIR}/scripts/cleanup.js" docker-down`. It stops this project's containers (kept with their volumes; `--rm` containers are left running, since stopping deletes them), quits Docker Desktop (Windows, macOS) and shuts WSL down (Windows). Other running containers and WSL distros are left and named. Restart with `docker desktop start`, then `docker compose up -d`.
2. The `Stop` hook does the same after a turn that used Docker, unless background tasks run. `AGENT_BRAIN_DOCKER=keep` keeps a stack up. Run `docker-down --all` (every container, other projects' too) only when the user asks.

Finished project
3. Check no other session or terminal uses the project (apply deletes its dependencies). Run `docker desktop start` so containers and images are listed; plan before any `docker compose down`, which erases proof of ownership.
4. Run the plan, which changes nothing: `node "${CLAUDE_SKILL_DIR}/scripts/cleanup.js" plan --project <dir> --check "<command that proves main works>"`.
5. Show the whole plan output and ask what to delete; ask separately about volumes, which hold data.
6. Only after a yes, run `node "${CLAUDE_SKILL_DIR}/scripts/cleanup.js" apply --project <dir> --check "<command>" [--volumes] [--include-unproven]`. `--include-unproven` also removes what only a compose file names (another folder with the same compose name may own it): show those lines and ask by name.
7. For recorded global installs, list the undo commands; run only those the user names.
8. Run `node "${CLAUDE_SKILL_DIR}/../project-notebook/scripts/notebook.js" propose` and show the user any proposals (`project-notebook` rule 8). The script never deletes `.agent-brain/`.
9. Report what was removed, what was kept and why. Never delete by hand what the script keeps; quote its reason.

The script will not
10. Remove a worktree unless `origin` is on GitHub, the default branch equals `origin`'s, the main folder is clean and on it, `--check` passes, and the worktree is clean, merged and holds no ignored files such as `.env` (on Windows, no link pointing outside it). Squash-merged branches count as unmerged. It will not delete a dependency folder that git tracks or does not ignore, the project folder, branches or source files, or global packages and shared caches (`docker builder prune` clears every project's build cache: only when the user asks).

Good: `plan` output shown in full, user answers "delete containers, keep volumes", then `apply` without `--volumes`.
Bad: `apply --volumes` run because the project is "done".

## Checklist

- [ ] `docker-down` ran after the last Docker step; `docker ps` shows no project container unless kept on purpose
- [ ] `plan` ran before `apply`, and its whole output was shown to the user
- [ ] `apply` ran only after a yes; volumes and unproven items had their own yes
- [ ] `propose` ran and its proposals were shown
- [ ] No source file, branch or project folder was deleted
- [ ] Report lists removed, kept and the reason for each kept item

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.
