# Worked example: tracing the backfill bake-off run

One session of the brain arm of the backfill bake-off, run on 2026-11-29 with Node 20. The command:

```text
$ node trace.js ~/.claude/projects/<slug>/3a6d5fed-cea7-49e9-b4a4-b37a8705e443.jsonl
```

Output, trimmed to the lines the reading below uses (the model string after each agent type is left out):

```text
Wall time: 133 min 50 s, cost $10.56
Tool calls: main 60 (Read 17, PowerShell 15, Agent 11, Write 8, Skill 4, Edit 4, ScheduleWakeup 1)
            subagents 339 (Read 125, PowerShell 87, Edit 57, Write 28, Grep 16, Glob 13, SubagentHandback 10, Skill 3)
Skills: read:poteto-mode 6, ponytail-review 3, agent-contract 1, delivery-loop 1, ...
Agents spawned: data-reviewer, python-agent x4, pipeline-tester, ...
Stop hook: 3 runs, 0 blocked
Hook blocks: SubagentStop; SubagentStop; SubagentStop
Failed tool calls: PowerShell 24, Read 1
Repeated identical calls:
  x4 [a8fa62bd415929b9e] Read {file_path:"...\\results\\s1\\architecture.png"}
```

## Reading it

- Main thread made 60 calls and subagents 339: the lead delegated, as the rules ask. Eleven agents were spawned, and the type of each names its role (builder, tester, reviewer). A type outside the roles the plan named would stand out on this line.
- `read:poteto-mode` 6 is a skill used by reading its file, not through the `Skill` tool. Counting only `Skill` calls would have missed it.
- The stop hook never prevented continuation, but three `SubagentStop` hooks returned a blocking error: the code-changed gate made three builders go back and finish their checks. That gate earned its place in this run.
- 24 failed `PowerShell` calls out of 102 is the number to look into: open the transcript and group the errors.
- One image was read four times by the same subagent: the loop had no exit for a picture it could not judge. Add a cap there.

Same-day runs of the other arm (no brain) read side by side show which of these counts differ; the differences are the brain's contribution.
