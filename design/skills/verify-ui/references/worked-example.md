# Worked example: verifying a topic page before a gate

## Input situation

A Vite + React docs site. The builder says `/kafka/partitions` is done: the page shows a whiteboard-style
walkthrough with Next and Back. `package.json` has `"build": "vite build"` and `"preview": "vite preview"`; the
README says the theme choice is stored under the `localStorage` key `theme`. Nothing is in `docs/verify/` yet.

## Feature map (`docs/verify/features.md`, started from this skill's template)

```markdown
| Flow | Steps | Passes when | Status |
|---|---|---|---|
| smoke | open `/` and `/kafka/partitions` | both answer, a main landmark is visible, 0 console errors, no sideways scroll at 390 wide | live |
| walkthrough-next | on `/kafka/partitions` press Next twice, then Back | counter reads `3 / 4` then `2 / 4`; the lit node changes each press | live |
| dark | repeat smoke and walkthrough-next with `theme=dark` stored | same results in dark | live |
| search | type a topic in the header search | results list appears | pending (route has no search yet) |
```

Build and serve commands recorded under the table: `npm ci`, `npm run build`,
`npx vite preview --port 4173 --strictPort` (`--strictPort` exits instead of moving to another port).

## Launch and doctor (steps 0 to 2)

```bash
lsof -ti tcp:4173 -sTCP:LISTEN && { echo "port 4173 busy: stop"; exit 1; }
npm ci && npm run build
npx vite preview --port 4173 --strictPort > /tmp/preview.log 2>&1 &
for i in $(seq 60); do [ "$(curl -s -o /dev/null -w "%{http_code}" http://localhost:4173/)" = 200 ] && break; sleep 0.5; done
test "$(stat -c %Y dist/index.html)" -gt "$(git log -1 --format=%ct -- src)" || echo "build older than source: rebuild"  # macOS: stat -f %m
```

`vite preview` answers 200 with `index.html` for any path (SPA fallback), so a 200 on `/kafka/partitions`
proves nothing about the route. The route is proven by its `h1` in the snapshot.

## Drive (Playwright MCP calls, in order)

```text
browser_resize            {"width": 1440, "height": 900}
browser_navigate          {"url": "http://localhost:4173/"}
browser_snapshot          {}                                  -> main landmark, h1 "Pipeline docs"
browser_evaluate          {"function": "() => document.documentElement.scrollWidth > document.documentElement.clientWidth"}  -> false
browser_take_screenshot   {"filename": "<abs>/verify/smoke-home-light-1440.png", "scale": "css"}
browser_navigate          {"url": "http://localhost:4173/kafka/partitions"}
browser_snapshot          {}                                  -> h1 "Kafka partitions", button "Next", text "1 / 4"
browser_click             {"element": "Next button", "ref": "<ref from snapshot>"}   (twice)
browser_snapshot          {}                                  -> text "3 / 4"
browser_take_screenshot   {"filename": "<abs>/verify/walkthrough-next-kafka-partitions-light-1440.png", "scale": "css"}
browser_console_messages  {"level": "error", "all": true}    -> []
browser_resize            {"width": 390, "height": 844}       ... smoke again at 390
browser_evaluate          {"function": "() => localStorage.setItem('theme', 'dark')"}
browser_navigate          {"url": "http://localhost:4173/"}   ... dark flows, same checks
```

Controls are found by role and name from the snapshot; no coordinates. The click's `ref` comes from the latest
snapshot, never from an earlier one.

## Log (`verify/run-2026-11-28.md`)

```markdown
| Flow | Route | Theme | Width | Did | Saw | Result |
|---|---|---|---|---|---|---|
| smoke | / | light | 1440 | open | main, h1, 0 errors, no sideways scroll | PASS |
| walkthrough-next | /kafka/partitions | light | 1440 | Next x2, Back | 3 / 4, then 2 / 4; lit node moved | PASS |
| smoke | /kafka/partitions | light | 390 | open | scrollWidth 412 > clientWidth 390 | FAIL |
```

A FAIL at 390 stops the claim "the page works"; the handoff names the screenshot and the overflow.

## Cleanup

```bash
# after browser_close
kill $(lsof -ti tcp:4173 -sTCP:LISTEN)
lsof -ti tcp:4173 -sTCP:LISTEN || echo "port 4173 free"
rm -rf .playwright-mcp/
```

`lsof -ti :4173` without `-sTCP:LISTEN` also prints processes that hold a client connection to the port (a
browser, a `curl`), and killing those is not "the server you started".

Checked: ran the launch, readiness and cleanup shell steps against a stand-in server
(`python3 -m http.server 4173`): ready at 200, a missing path gave 404, `lsof -ti :4173` printed the server and a
connected client (two pids), `lsof -ti tcp:4173 -sTCP:LISTEN` printed only the server, port free after the kill.
The Vite commands and the MCP calls were not run (no Node project or Playwright MCP here); the log rows are an
example.
