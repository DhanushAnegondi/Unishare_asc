# Worked example: closing out the orders pipeline

The user says "the project is done, clean it up". The project is `~/code/orders-pipeline` (git, `origin` on GitHub, Compose stack `orders` with Postgres, a second compose file `compose.test.yml` naming `orders-test`). Three linked worktrees exist. Another project, `~/code/shop`, also runs a `postgres:16.4` container.

Everything below is real output of `scripts/cleanup.js` (unchanged), run on Linux with Node 22 against a scratch copy of that layout. Git ran for real against a local bare repository standing in for GitHub (an `insteadOf` rewrite of the `https://github.com/...` URL, the same trick the script's tests use). Docker was a stub on `PATH` that answers `ps`, `inspect`, `compose config`, `network ls`, `volume ls` and `image inspect`, and records every other call; its container IDs are short (`a1`), where a real engine prints 64 hex characters. Home-folder paths are shortened to `~/code`.

## 1. Preconditions

| Check | Why | Result |
|---|---|---|
| No other session or terminal in the project | `apply` deletes `.venv` and caches under a running process | User confirmed |
| Docker engine reachable | Without it the Docker section prints `engine not reachable` and lists nothing | `docker desktop start` (Docker Desktop 4.37+ CLI) |
| No `docker compose down` yet | It removes the containers whose labels prove ownership; volumes would then show as unproven | Stack still defined |
| A command that proves `main` works | Worktree removal is blocked without `--check` | `PYTHONPATH=src python3 -m pytest -q` |

## 2. Plan

```bash
node "${CLAUDE_SKILL_DIR}/scripts/cleanup.js" plan --project ~/code/orders-pipeline --check "PYTHONPATH=src python3 -m pytest -q"
```

```text
PLAN (nothing is changed) for ~/code/orders-pipeline

Git worktrees
  keep   ~/code/wt-fix-refunds: has commits that are not in origin/main
  keep   ~/code/wt-spike-duckdb: ignored files that would be lost: .env
  remove ~/code/wt-feat-backfill (after "PYTHONPATH=src python3 -m pytest -q" passes on main)

Docker
  keep   network orders-test_default (named by a compose file, no container proves it is yours; --include-unproven after checking)
  keep   volume orders-test_pgdata (named by a compose file, no container proves it is yours; --include-unproven after checking)
  remove container a1
  remove container a2
  remove network orders_default
  keep   volume orders_pgdata (holds data; add --volumes to delete)
  remove image orders-loader

Dependency and build folders
  remove .pytest_cache (0.0 MB)
  remove .ruff_cache (0.0 MB)
  remove .venv (0.0 MB)
  remove src/orders_pipeline/__pycache__ (0.0 MB)
  remove tests/__pycache__ (0.0 MB)

Global installs recorded for this project (never removed automatically; other projects may use them)
  uv tool install sqlfluff  ->  undo: uv tool uninstall
  npm i -g serve  ->  undo: npm uninstall -g
```

Reading it the way the user needs it:

- `plan` did not run the check; the "after ... passes" note means `apply` will run it on `main` first and keep every worktree if it fails.
- `wt-fix-refunds` holds an unpushed commit, `wt-spike-duckdb` an ignored `.env`. Both stay; the reasons go to the user verbatim.
- `a1` and `a2` are the containers; map IDs to names before asking (`docker ps -a --filter id=a1 --format '{{.Names}}'` gives `orders-postgres-1`).
- `postgres:16.4` is not listed: `shop-postgres-1` uses it, so the script leaves the image. Only `orders-loader`, built by this project, is removed.
- `orders-test_*` are unproven: only `compose.test.yml` names them, no container carries the label. They stay unless the user names them.
- The undo lines are prefixes: the actual commands are `uv tool uninstall sqlfluff` and `npm uninstall -g serve`.

## 3. Ask, then apply

Questions put to the user, volumes separately:

1. Remove worktree `wt-feat-backfill`, containers `orders-postgres-1` and `orders-loader-1`, network `orders_default`, image `orders-loader` and the dependency folders? - yes
2. Delete volume `orders_pgdata` (Postgres data for this project)? - no, keep it
3. Remove `orders-test_default` and `orders-test_pgdata`, named only by `compose.test.yml`? - no
4. Run `uv tool uninstall sqlfluff`? `npm uninstall -g serve`? - sqlfluff yes, serve no (used elsewhere)

```bash
node "${CLAUDE_SKILL_DIR}/scripts/cleanup.js" apply --project ~/code/orders-pipeline --check "PYTHONPATH=src python3 -m pytest -q"
```

```text
APPLYING for ~/code/orders-pipeline

.....                                                                    [100%]
Git worktrees
  keep   ~/code/wt-fix-refunds: has commits that are not in origin/main
  keep   ~/code/wt-spike-duckdb: ignored files that would be lost: .env
  removed ~/code/wt-feat-backfill

Docker
  keep   network orders-test_default (named by a compose file, no container proves it is yours; --include-unproven after checking)
  keep   volume orders-test_pgdata (named by a compose file, no container proves it is yours; --include-unproven after checking)
  removed container a1
  removed container a2
  removed network orders_default
  keep   volume orders_pgdata (holds data; add --volumes to delete)
  removed image orders-loader

Dependency and build folders
  removed .pytest_cache (0.0 MB)
  ...
Global installs recorded for this project (never removed automatically; other projects may use them)
  uv tool install sqlfluff  ->  undo: uv tool uninstall
  npm i -g serve  ->  undo: npm uninstall -g

left Docker running; other containers are up: shop-postgres-1
```

Exit code 0. The pytest dots at the top are the `--check` run on `main`, printed before the worktree section. Docker calls the stub recorded: `rm -f a1`, `rm -f a2`, `network rm orders_default`, `rmi orders-loader`. Docker Desktop was not quit because `shop-postgres-1` is running; on Linux there is no Desktop to quit in any case. Then, on the user's yes to item 4 only: `uv tool uninstall sqlfluff`.

## 4. Refusals seen on the way

```text
$ node cleanup.js plan --project ~/code
refused: ~/code is no project marker (.git, package.json, pyproject.toml, Dockerfile, docker-compose.yml, docker-compose.yaml, compose.yml, compose.yaml); point at one project, not a folder of projects
(exit 1)

$ node cleanup.js plan --project ~/code/orders-pipeline --check
usage: cleanup.js docker-down|plan|apply [--project DIR] [--all] [--volumes] [--include-unproven] [--check "CMD"]
(exit 2)
```

## 5. Report to the user

```markdown
Removed: worktree wt-feat-backfill; containers orders-postgres-1, orders-loader-1; network orders_default;
  image orders-loader; .venv, .pytest_cache, .ruff_cache, two __pycache__ folders; uv tool sqlfluff.
Kept: volume orders_pgdata (your choice, holds the Postgres data); wt-fix-refunds (unpushed commit "refunds wip");
  wt-spike-duckdb (ignored .env); orders-test network and volume (only compose.test.yml names them);
  image postgres:16.4 (used by shop-postgres-1); npm global serve (your choice).
Docker: left running because shop-postgres-1 is up.
```

Checked: ran `cleanup.js` `hook` (PostToolUse install record), `plan`, `apply` and the two refusals with Node 22.23.5 and git 2.43.0 against a scratch repository and worktrees, with Docker replaced by a recording stub; the script was not modified.
