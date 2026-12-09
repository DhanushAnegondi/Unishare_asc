# Worked example: reviewing a weak skill draft

A contributor proposes `plugins/data-engineering/skills/Kafka_Consumers/SKILL.md`. The review applies [SKILL.md](../SKILL.md); finding references name its sections. The emoji in the draft is shown as `[rocket emoji]`.

## Draft as submitted

````markdown
---
name: Kafka_Consumers
description: Kafka stuff
---

# Kafka Consumers [rocket emoji]

Apache Kafka is a distributed event streaming platform originally developed at LinkedIn. This skill helps you build robust, seamless consumers that leverage Kafka's power.

## Tips

- You might want to consider using kafka-python, it is pretty easy.
- Connect with `zookeeper.connect=localhost:2181`.
- Auto commit is usually fine.
- If processing fails, `time.sleep(5)` and try again.
- Use a Lambda architecture: Kafka for speed, a nightly batch for correctness.
- Decide between batch and streaming based on latency (see the table below).
- Type hints: `def handle(msgs: List[dict]) -> None`.
- Package with `setup.py`.

## Sources

A great Medium post on Kafka best practices.
````

## Review findings

Structure and behavior are reviewed separately (Workflow and validation). The first table is mechanical and the script below catches it; the second needs a reviewer who reads the siblings.

| # | Finding | Standard | Fix |
|---|---|---|---|
| 1 | `name: Kafka_Consumers` has capitals and an underscore, and the folder matches it | Skill file: name 1-64 lowercase letters, digits, hyphens, equal to folder | Rename folder and name to `kafka-consumers` |
| 2 | `description: Kafka stuff` states no capability and no trigger | Skill file: description covers capability and when to use | Capability, "Use when", and "Not for" naming the siblings |
| 3 | Emoji in the title; `robust`, `seamless`, `leverage` | Last line of Skill file | Removed |
| 4 | "might want to consider", "pretty easy", "usually fine" | No hedging filler | Rules stated as imperatives with a default |
| 5 | Opening paragraph defines Kafka and its history | Write for an agent that already programs | Deleted |
| 6 | `List[dict]` from `typing`, `setup.py` | Current practice: no `typing.List`, no `setup.py` | Dropped; packaging belongs to `python-standards` |
| 7 | Lambda architecture as the default | Current practice: no Lambda architecture as a default | Dropped; pattern choice belongs to `pipeline-design-patterns` |
| 8 | `zookeeper.connect` for a consumer | No deprecated tools; name versions where behavior changed | Rule 9 names `bootstrap.servers`, the pre-0.9 consumer and Kafka 4.0 |
| 9 | "Tips" list: nothing a reviewer can mark pass or fail | Rules are numbered, imperative, checkable | Ten numbered rules, each tied to a config key, callback or metric |
| 10 | "A great Medium post" | Sources: primary sources by name, no blog spam | Kafka docs and KIPs, librdkafka docs, client API docs |

| # | Finding | Standard | Fix |
|---|---|---|---|
| 11 | "Decide between batch and streaming based on latency" repeats the selection table in `pipeline-design-patterns` | No duplication across skills | Pointer in the first paragraph and in the description |
| 12 | "Auto commit is usually fine" is wrong for a sink: offsets can commit before the write lands | Defaults state the choice and the deviation condition | Rule 1 and the Checklist's first item |
| 13 | `time.sleep(5)` retry on the poll thread stalls every partition and can exceed `max.poll.interval.ms` | Rules carry a short "why" where it is not obvious | Rules 5 and 6: poll budget and a DLQ |
| 14 | No test guidance; the replay property belongs to the testing skill | Point to a sibling, read its instructions | Checklist item points to `pipeline-testing` for the replay test |
| 15 | Two claims needed checking before they went into the fix: librdkafka's `isolation.level` default and which consumer used ZooKeeper | Current practice only | Defaults row says `read_committed` is librdkafka's default; rule 9 says only the pre-0.9 consumer used ZooKeeper |

## Corrected SKILL.md

````markdown
---
name: kafka-consumers
description: "Write and review Python Kafka consumers that land data in a warehouse or lake: offset commits, rebalances, idempotent sinks, poison messages and lag. Use when building or changing a consumer service. Not for choosing batch versus streaming (`pipeline-design-patterns`) or for its tests (`pipeline-testing`)."
---

# Kafka consumers

Pattern choice (CDC, streaming engine, sink pattern) lives in `pipeline-design-patterns`; Python style in `python-standards`. This skill covers the consumer process itself.

## Rules

1. `enable.auto.commit=false`, or keep it on with `enable.auto.offset.store=false` and call `store_offsets(msg)` only after the sink write succeeds. An offset is never committed before its record is durable.
2. The sink is idempotent: upsert on the business key, or on `(topic, partition, offset)` for append sinks. Delivery is at-least-once; a replayed batch converges.
3. Commit synchronously in the `on_revoke` callback passed to `subscribe()`, so a rebalance does not replay a finished batch to the next owner.
4. `partition.assignment.strategy=cooperative-sticky` and a stable `group.instance.id` per pod, so a rolling restart does not stop the whole group.
5. Keep work per poll under `max.poll.interval.ms` (default 300000). Batch size is set from measured p99 sink latency, not raised to hide slow writes.
6. A record that fails N times (default 3) goes to `<topic>.dlq` with the error, source partition and offset in headers; the consumer moves on. No `sleep` retry loop on the poll thread.
7. Deserialize with the Schema Registry deserializer for the topic's format; an unknown schema id is a DLQ record, not a crash loop.
8. Expose per-partition lag from librdkafka statistics (`statistics.interval.ms`, `consumer_lag`) and alert on lag growth over 15 minutes, not on a fixed lag value.
9. Connect with `bootstrap.servers` only. Only the pre-0.9 consumer went through ZooKeeper, and Kafka 4.0 removed ZooKeeper entirely.
10. Shutdown on SIGTERM: stop polling, finish the in-flight batch, commit, `close()`.

## Defaults

| Need | Default | Deviate when |
|---|---|---|
| Client | `confluent-kafka` (librdkafka) | JVM service: Java client |
| Isolation | `read_committed` (librdkafka default) | none for transactional producers |
| Group protocol | classic with cooperative-sticky | brokers on Kafka 4.0+ and a client that supports `group.protocol=consumer` (KIP-848) |
| Sink write | batch upsert per poll batch | sub-second latency SLA: per-record with idempotent key |

## Checklist

- [ ] Offsets stored or committed only after a durable sink write
- [ ] Replay of the same batch leaves the sink unchanged (test in `pipeline-testing` style)
- [ ] Rebalance callbacks commit; cooperative-sticky and static membership set
- [ ] DLQ with headers; no sleep on the poll thread
- [ ] Lag metric and growth alert exist; SIGTERM path tested

## Sources

Apache Kafka documentation (consumer configs, KIP-429, KIP-345, KIP-848, 4.0 release notes); librdkafka CONFIGURATION.md and STATISTICS.md; confluent-kafka-python API docs; Confluent Schema Registry docs.
````

Size: 3.1 KB, well under the 500-line and 5000-token guidance; no `references/` needed yet. Test guidance stays in `pipeline-testing`.

## Mechanical check

The script covers the findings a regex can see (1-4, 6-10). Findings 5 and 11-15 need the reviewer.

```python
"""Check a SKILL.md against the house standard's mechanical rules. Usage: check_skill.py <skill-dir>"""
import pathlib, re, sys

d = pathlib.Path(sys.argv[1])
text = (d / "SKILL.md").read_text()
fm = re.match(r"^---\n(.*?)\n---\n", text, re.S)
bad = []
if not fm:
    sys.exit("no frontmatter")
meta = dict(re.findall(r"^(\w[\w-]*): (.*)$", fm.group(1), re.M))
name, desc = meta.get("name", ""), meta.get("description", "").strip('"')
if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 64:
    bad.append(f"name {name!r} breaks the 1-64 lowercase/digit/hyphen rule")
if name != d.name:
    bad.append(f"name {name!r} differs from folder {d.name!r}")
if not 1 <= len(desc) <= 1024 or not re.search(r"\b[Uu]se (when|for)\b", desc):
    bad.append("description lacks length 1-1024 or a when-to-use clause")
if not re.search(r"\bNot for\b", desc):
    bad.append("description names no sibling for when not to use it")
for word in ("robust", "seamless", "leverage", "comprehensive"):
    if re.search(word, text, re.I):
        bad.append(f"marketing word: {word}")
for pat, why in ((r"might want to|usually fine|pretty easy", "hedging filler"), (r"\[\w+ emoji\]|[\U0001F300-\U0001FAFF]", "emoji"),
                 (r"typing\.List|\bList\[", "typing.List"), (r"setup\.py", "setup.py"), (r"[Ll]ambda architecture", "Lambda architecture"),
                 (r"zookeeper\.connect", "ZooKeeper connection (removed in Kafka 4.0)"), (r"time\.sleep", "sleep retry")):
    if re.search(pat, text):
        bad.append(why)
if not re.search(r"^## Rules\n\n1\. ", text, re.M):
    bad.append("no numbered Rules section")
for block in re.findall(r"```\w*\n(.*?)```", text, re.S):
    if block.count("\n") > 15:
        bad.append("code block over 15 lines")
if len(text.splitlines()) >= 500:
    bad.append("entry over 500 lines")
print(f"{d.name}: " + ("pass" if not bad else "; ".join(bad)))
sys.exit(1 if bad else 0)
```

```text
$ python3 check_skill.py draft/Kafka_Consumers
Kafka_Consumers: name 'Kafka_Consumers' breaks the 1-64 lowercase/digit/hyphen rule; description lacks length 1-1024 or a when-to-use clause; description names no sibling for when not to use it; marketing word: robust; marketing word: seamless; marketing word: leverage; hedging filler; emoji; typing.List; setup.py; Lambda architecture; ZooKeeper connection (removed in Kafka 4.0); sleep retry; no numbered Rules section
$ python3 check_skill.py fixed/kafka-consumers
kafka-consumers: pass
```

`claude plugin validate` (Claude Code 2.1.332) on a scratch plugin holding each version returned "Validation passed with warnings" for both. It listed the draft as `kafka-demo:Kafka_Consumers` and raised nothing about the name, the description or the prose; its warnings were about the plugin manifest (version, author, license, icon). So the validator run is reported, but it is not evidence for findings 1-15. `skills-ref validate` is not installed here.

Not done: the behavioral check of giving an agent a consumer task with the new skill loaded and reading what it produces. A passing script shows the structure is right, not that the skill improves decisions.

Checked: ran `check_skill.py` on both versions (Python 3.13.18), parsed both frontmatter blocks with PyYAML 6.0.3, and ran `claude plugin validate` on a scratch plugin per version; behavioral evaluation not run.
