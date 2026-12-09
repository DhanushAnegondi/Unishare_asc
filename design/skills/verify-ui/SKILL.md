---
name: verify-ui
description: "Drive the built UI through Playwright and capture PASS or FAIL per flow. Use before saying a page or route works."
---

# Verify UI

Surface: the project's built or dev-served app, in Chromium through `mcp__playwright__*`. Take the build and serve
commands and the port from the README, package scripts or CLAUDE.md; record them in `docs/verify/features.md`
(start from this skill's `features/README.md`; never write into the skill folder).
The `mcp__playwright__*` tools come from `claude mcp add playwright npx @playwright/mcp@latest`; without them use a
`@playwright/test` script, or report the flows as not verified.

## Launch
0. Install dependencies in a fresh worktree. The port must be free before serving, else stop.
1. Build with the project's build command.
2. Serve in the background. Ready when this prints 200: `curl -s -o /dev/null -w "%{http_code}" http://localhost:<port>/`
   (Windows PowerShell: `curl.exe -s -o NUL -w "%{http_code}" http://localhost:<port>/`).
Never run two builds in one working tree at once.

## Doctor
The port answers 200, the build output is newer than the last commit that touched the source, and the server is
yours (the port was free before launch). Otherwise rebuild or stop.

## Drive
- Open routes with `browser_navigate`; find controls by role and name (`browser_snapshot`), never by coordinates.
- Theme: default first; set the other by storing the choice, then reloading.
- Check `browser_console_messages` (`level: "error"`, `all: true`) after every flow: any error is a FAIL.
- Sideways scroll: `document.documentElement.scrollWidth > clientWidth` is a FAIL. Compare with `clientWidth`, not
  `innerWidth`: a classic scrollbar takes 15px of the 390.
- Widths: 1440x900 and 390x844, the same as every other design check here.

## Evidence
Screenshots and a short log per run in the project's results or verify folder, named
`<flow>-<route>-<theme>-<width>.png` (route `/` is `home`; pass `scale: "css"` and an absolute path inside your
working tree), plus one log: route, what was done, what was seen, PASS or FAIL per flow.
Capture the action and the state after it. Look at every screenshot you save.

## Cleanup
Close the browser (`browser_close`). Stop your server by the pid listening on the port, never by
process name (PowerShell: `Get-NetTCPConnection -LocalPort <port> -State Listen`, then `Stop-Process -Id <pid>`;
macOS and Linux: `lsof -ti tcp:<port> -sTCP:LISTEN`, then `kill <pid>`).
Delete the MCP's `.playwright-mcp/` folder. Keep the evidence and confirm the port is
free.

## Flows
`docs/verify/features.md` lists every flow and its status. A flow for a route that does not exist is `pending`, not PASS.
Keep the map current at each milestone end.

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.