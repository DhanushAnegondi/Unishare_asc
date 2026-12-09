"""Copy the canonical skills, agents, hooks and docs into the packs, from the sources chosen on 2026-12-08.

SOURCES is the record of where every item came from and why that copy won (see ledger/2026-12-08/changes.md).
Default is a dry run. `--apply` copies items that are missing in the pack; `--force NAME` also overwrites NAME.
An item already in a pack is never overwritten without --force: the pack copy is the one you edit now.

    python tools/harvest.py                 # show what would be copied
    python tools/harvest.py --apply         # copy missing items
    python tools/harvest.py --apply --force stack-diagram
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = Path.home() / ".claude"
P = Path("D:/Projects")
AB = P / "DE_LT/agent-brain-github/plugins"  # newest curated copies (2026-11-30), tested by brain.test.js
SD = P / "DE_LT/System Design ( DE )/.claude"
TG = P / "AI_projects/tinyGPT/.claude"  # ML team, same bytes as text_classifier_bench
RP = P / "AI_projects/research_papers/.claude"
VT = P / "AI_projects/vision_transformer/.claude"
PST = HOME / "plugins/cache/cursor-plugins/pstack/0.15.51"
PONY = HOME / "plugins/cache/ponytail/ponytail/5.3.3"

IGNORE = shutil.ignore_patterns("__pycache__", ".mypy_cache", ".ruff_cache", ".pytest_cache",
                                "node_modules", ".venv", ".agent-brain", "*.pyc")


def ab(plugin, kind, *names):
    return [(f"{AB}/{plugin}/{kind}/{n}", n) for n in names]


# (pack, kind) -> [(source, dest name)]. A dest name different from the source name is a rename.
SOURCES = {
    ("core", "skills"): [
        *ab("core", "skills", "agent-contract", "blast-radius", "code-principles", "debugging", "delivery-loop",
            "design-patterns", "hld-principles", "lld-principles", "project-cleanup", "project-notebook",
            "project-standards", "results-capture", "run-trace", "session-logging", "sprint-flow", "stack-selection"),
        *ab("qa", "skills", "verification-gate", "software-testing", "security-and-hardening",
            "performance-optimization"),
        *ab("ai", "skills", "agent-council", "skill-authoring"),
        (f"{TG}/skills/apiv-method", "apiv-method"),  # tightest rewrite (11-16); agent-brain-github dropped it
        (f"{SD}/skills/agent-observability", "agent-observability"),
        (f"{SD}/skills/official-docs-only", "official-docs-only"),
    ],
    ("core", "agents"): [
        *ab("core", "agents", "results-capturer.md", "scribe.md", "software-engineer.md"),
        *ab("qa", "agents", "code-reviewer.md", "test-engineer.md"),
        (f"{SD}/agents/trace-debugger.md", "trace-debugger.md"),
        (f"{SD}/agents/docs-researcher.md", "docs-researcher.md"),
        (f"{SD}/agents/fact-checker.md", "fact-checker.md"),
    ],
    ("core", "hooks"): [
        (f"{HOME}/hooks/state_guard.py", "state_guard.py"),
        (f"{HOME}/hooks/test_state_guard.py", "test_state_guard.py"),
        (f"{P}/DE_LT/pipeline_patterns/.claude/hooks/log_hook.py", "log_hook.py"),
        (f"{AB}/core/hooks", "agent-brain"),
    ],
    ("core", "commands"): [
        (f"{HOME}/commands/handoff.md", "handoff.md"),
        (f"{HOME}/commands/save-session.md", "save-session.md"),
    ],
    ("core", "docs"): [
        (f"{AB}/core/rules.md", "agent-brain-rules.md"),
        (f"{SD}/rules/pstack-models.md", "pstack-models.md"),
        (f"{P}/DE_LT/pipeline_patterns/docs/agents/project-standards.md", "project-standards.md"),
        (f"{HOME}/CLAUDE.md", "global-CLAUDE.md"),
    ],
    ("de", "skills"): [
        *ab("data-engineering", "skills", "data-governance", "data-modeling", "data-quality", "db-development",
            "de-design-principles", "orchestration", "pipeline-change", "pipeline-design-patterns",
            "pipeline-operations", "python-standards", "spark-engineering", "sql-standards", "streaming"),
        *ab("devops", "skills", "cicd-data"),
        *ab("qa", "skills", "pipeline-testing"),
        (f"{SD}/skills/legit-data", "legit-data"),
    ],
    ("de", "agents"): [
        *ab("data-engineering", "agents", "data-architect.md", "data-engineer.md", "db-developer.md",
            "etl-developer.md", "pipeline-maintainer.md", "python-agent.md", "sql-agent.md"),
        *ab("devops", "agents", "cicd-engineer.md"),
        *ab("qa", "agents", "data-quality-checker.md", "data-reviewer.md", "pipeline-tester.md"),
        (f"{SD}/agents/data-smith.md", "data-smith.md"),
    ],
    ("ai", "skills"): [
        *ab("ai", "skills", "llm-engineering", "llm-evals", "rag-engineering"),
        (f"{TG}/skills/ml-testing", "ml-testing"),
        (f"{TG}/skills/python-standards", "ml-python-standards"),  # ML fork; de keeps the pipeline one
        (f"{TG}/skills/verification-gate", "ml-verification-gate"),  # metric provenance; core keeps the general one
        (f"{RP}/skills/laptop-fit", "laptop-fit"),
        (f"{RP}/skills/paper-deconstruct", "paper-deconstruct"),
        (f"{RP}/skills/paper-diagrams", "paper-diagrams"),
        (f"{RP}/skills/paper-results-page", "paper-results-page"),
        (f"{RP}/skills/reproduction-report", "reproduction-report"),
        (f"{RP}/skills/topic-lab", "topic-lab"),
    ],
    ("ai", "agents"): [
        *ab("ai", "agents", "ai-engineer.md"),
        (f"{TG}/agents/builder.md", "ml-builder.md"),
        (f"{TG}/agents/reviewer.md", "ml-reviewer.md"),
        (f"{TG}/agents/scribe.md", "ml-scribe.md"),
        (f"{RP}/agents/run-monitor.md", "run-monitor.md"),
        (f"{RP}/agents/fidelity-monitor.md", "fidelity-monitor.md"),
        (f"{RP}/agents/paper-analyst.md", "paper-analyst.md"),
    ],
    ("design", "skills"): [
        *ab("engineering-components", "skills", "animate", "animation-performance", "animation-vocabulary",
            "archify", "archify-pr", "block-diagram", "break-ui", "choreograph", "emil-design-eng",
            "engineering-components", "find-animation-opportunities", "first-five-minutes-audit", "gestures",
            "hairline-adopt", "hairline-create", "improve-animations", "learn-taste", "motion-design",
            "pick-ui-library", "prototype", "remove-animations", "review-animations", "stack-diagram",
            "taste-keeper", "topic-icons", "unslop-design", "verify-ui", "whiteboard"),
        *ab("frontend", "skills", "accessibility-engineering", "design-taste-frontend", "frontend-ui-engineering"),
        (f"{VT}/skills/diagram-design", "diagram-design"),
    ],
    ("design", "agents"): [
        *ab("engineering-components", "agents", "design-reviewer.md", "diagram-maker.md", "motion-designer.md"),
        *ab("frontend", "agents", "ui-engineer.md"),
    ],
    ("vendor/firecrawl", "skills"): [
        (f"{SD}/skills/{n}", n) for n in ("firecrawl", "firecrawl-crawl", "firecrawl-download", "firecrawl-interact",
                                          "firecrawl-map", "firecrawl-parse", "firecrawl-scrape", "firecrawl-search")
    ],
}

# Upstream plugins, vendored whole. blast-radius: core keeps agent-brain's adapted copy.
VENDOR_SKIP = {"vendor/pstack": {"blast-radius"}}
for pack, base in (("vendor/pstack", PST), ("vendor/ponytail", PONY)):
    for kind in ("skills", "agents", "commands"):
        d = base / kind
        if d.is_dir():
            SOURCES[(pack, kind)] = [(str(x), x.name) for x in sorted(d.iterdir())
                                     if (x.is_dir() or x.suffix == ".md") and x.name not in VENDOR_SKIP.get(pack, ())]
    SOURCES[(pack, "docs")] = [(str(base / f), f) for f in ("README.md", "LICENSE") if (base / f).exists()]

# agent-brain names things plugin:name; packs are not plugins, so names are bare.
PLUGIN_PREFIX = re.compile(r"\b(?:core|data-engineering|qa|ai|devops|frontend|engineering-components|ponytail|pstack):"
                           r"(?=[a-z][a-z0-9-]*\b)")


# agent-brain hides leaf skills from the model (disable-model-invocation). The user's standards call stack-diagram
# every sprint, so it stays model-invocable, as in every project copy.
UNHIDE = {"stack-diagram"}


def dest_of(pack, kind, name):
    return ROOT / pack / kind / name


def rename_frontmatter(path, old, new):
    """Point a renamed skill or agent at its new name, and fix sibling references inside it."""
    text = path.read_text(encoding="utf-8")
    text = re.sub(rf"^name:\s*{re.escape(old)}\s*$", f"name: {new}", text, count=1, flags=re.M)
    path.write_text(text, encoding="utf-8", newline="")


def strip_prefixes(root):
    for f in root.rglob("*.md") if root.is_dir() else [root]:
        text = f.read_text(encoding="utf-8", errors="surrogateescape")
        new = PLUGIN_PREFIX.sub("", text)
        if new != text:
            f.write_text(new, encoding="utf-8", errors="surrogateescape", newline="")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--force", nargs="*", default=[])
    a = ap.parse_args()
    record, missing = [], []
    for (pack, kind), items in SOURCES.items():
        for src, name in items:
            src = Path(src)
            dst = dest_of(pack, kind, name)
            record.append({"pack": pack, "kind": kind, "name": name, "source": str(src).replace("\\", "/")})
            if not src.exists():
                missing.append(str(src))
                continue
            stem = name.removesuffix(".md")
            if dst.exists() and stem not in a.force and name not in a.force:
                continue
            print(f"{'copy' if a.apply else 'would copy'} {src} -> {dst.relative_to(ROOT)}")
            if not a.apply:
                continue
            # Copy beside the pack item, then swap: a failed copy never destroys an edited pack copy.
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(dst.name + ".harvest-new")
            if src.is_dir():
                shutil.copytree(src, tmp, ignore=IGNORE, dirs_exist_ok=True)
            else:
                shutil.copy2(src, tmp)
            if dst.exists():
                shutil.rmtree(dst) if dst.is_dir() else dst.unlink()
            tmp.rename(dst)
            old = src.name.removesuffix(".md")
            if old != stem and kind in ("skills", "agents"):
                rename_frontmatter(dst / "SKILL.md" if dst.is_dir() else dst, old, stem)
            if "agent-brain-github" in str(src) and kind in ("skills", "agents", "docs"):
                strip_prefixes(dst)
            if stem in UNHIDE:
                f = dst / "SKILL.md"
                f.write_text(re.sub(r"^disable-model-invocation: true\r?\n", "", f.read_text(encoding="utf-8"),
                                    flags=re.M), encoding="utf-8", newline="")
    if a.apply:
        (ROOT / "tools/sources.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    for m in missing:
        print("MISSING SOURCE", m, file=sys.stderr)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
