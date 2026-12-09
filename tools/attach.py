"""Attach Unishare packs to a project: live links, no copies.

    python D:/Projects/Unishare_asc/tools/attach.py <project> --packs core,design,de
    python D:/Projects/Unishare_asc/tools/attach.py <project>            # re-sync the packs already attached
    python D:/Projects/Unishare_asc/tools/attach.py <project> --detach

What it writes in <project>:
  .claude/unishare            link to this layer (catalog, tools)
  .claude/rules/uni-<pack>.md a copy of each pack's RULES.md (Claude Code loads that folder only as real files)
  .claude/skills/<name>       one link per skill of each pack
  .claude/agents/uni-<pack>   one link per pack's agents folder
  .claude/commands/uni-<pack> one link per pack's commands folder, when it has one
  .claude/unishare.json       what is attached, so a rerun syncs and --detach undoes it
  CLAUDE.md                   one marked block naming the packs (created from the template if missing)
  .gitignore                  one marked block ignoring the links
  ledger/                     STATE.md, reviewer-brief.md, lessons.md, only if missing

Links are directory junctions on Windows (no admin rights needed) and symlinks elsewhere. Edit a skill in the
layer and every attached project sees it at once. A project's own skill of the same name is never replaced,
and a skill already in ~/.claude/skills is skipped so it is not listed twice.
"""
import argparse
import json
import os
import re
import shutil
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKS = ["core", "de", "ai", "design", "vendor/pstack", "vendor/ponytail", "vendor/firecrawl"]
ALIASES = {"pstack": "vendor/pstack", "ponytail": "vendor/ponytail", "firecrawl": "vendor/firecrawl"}
DEFAULT_PACKS = ["core", "design"]
BEGIN, END = "<!-- unishare:begin -->", "<!-- unishare:end -->"
GBEGIN, GEND = "# unishare:begin", "# unishare:end"
MANIFEST = Path(".claude/unishare.json")


def is_link(p):
    p = Path(p)
    if p.is_symlink():
        return True
    try:
        st = os.lstat(p)
    except OSError:
        return False
    return getattr(st, "st_reparse_tag", 0) == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1)


def make_link(link, target):
    link.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link, target_is_directory=True)


def remove_link(link):
    """Remove the link only. rmdir on a junction or unlink on a symlink never touches the target."""
    if os.name == "nt" and os.path.isdir(link):
        os.rmdir(link)  # junction or directory symlink
    else:
        os.unlink(link)


def slug(pack):
    return "uni-" + pack.split("/")[-1]


def replace_block(text, begin, end, block):
    """Replace the last begin..end block (the one this tool wrote); a stray marker elsewhere is left as text."""
    e = text.rfind(end)
    b = text.rfind(begin, 0, e) if e >= 0 else -1
    if b >= 0:
        text = text[:b].rstrip("\n") + "\n" + text[e + len(end):].lstrip("\n")
    text = text.strip("\n")
    if block:
        text = (text + "\n\n" if text else "") + block
    return text + "\n" if text else ""


def preloads(agent_file):
    """Skill names in an agent's `skills:` frontmatter, inline (`a, b`) or as a YAML list."""
    m = re.match(r"---\r?\n(.*?)\r?\n---", agent_file.read_text(encoding="utf-8", errors="replace"), re.S)
    if not m:
        return []
    names, in_list = [], False
    for line in m.group(1).splitlines():
        if line.startswith("skills:"):
            inline = line.split(":", 1)[1].strip().strip("[]")
            names += [s.strip() for s in inline.split(",") if s.strip()]
            in_list = not inline
        elif in_list and line.strip().startswith("- "):
            names.append(line.strip()[2:].strip())
        elif in_list and line.strip():
            in_list = False
    return names


def with_dependencies(root, packs):
    """Add every pack that holds a skill an attached agent preloads; otherwise that agent starts without it."""
    home = {d.name: p for p in PACKS if (root / p / "skills").is_dir() for d in (root / p / "skills").iterdir()}
    packs, added = list(packs), []
    for pack in packs:  # grows while iterating: dependencies of added packs are resolved too
        for f in sorted((root / pack / "agents").glob("*.md")) if (root / pack / "agents").is_dir() else []:
            for s in preloads(f):
                need = home.get(s)
                if need and need not in packs:
                    packs.append(need)
                    added.append(f"{need} (agent {f.stem} preloads {s})")
    return packs, added


def plan(root, packs, global_skills):
    """Every link this attach should own: {project-relative path: target}."""
    want = {".claude/unishare": root}
    skipped = []
    for pack in packs:
        base = root / pack
        sk = base / "skills"
        if sk.is_dir():
            for d in sorted(sk.iterdir()):
                if not (d / "SKILL.md").is_file():
                    continue
                if (global_skills / d.name).exists():
                    skipped.append(f"{d.name} (in ~/.claude/skills)")
                    continue
                want.setdefault(f".claude/skills/{d.name}", d)
        for kind in ("agents", "commands"):
            if (base / kind).is_dir() and any((base / kind).iterdir()):
                want[f".claude/{kind}/{slug(pack)}"] = base / kind
    return want, skipped


def write_claude_md(proj, root, packs):
    f = proj / "CLAUDE.md"
    if f.exists():
        text = f.read_text(encoding="utf-8")
    else:
        tpl = root / "core" / "templates" / "CLAUDE.md"
        text = tpl.read_text(encoding="utf-8") if tpl.exists() else f"# {proj.name}\n"
    block = ""
    if packs:
        block = (f"{BEGIN}\n## Shared layer (Unishare_asc)\n\nPacks: {', '.join(packs)}. Their rules load from "
                 f"`.claude/rules/uni-*.md`; skills and agents are linked from `{root}`. Catalog: "
                 f"`.claude/unishare/CATALOG.md`. Change packs: `python .claude/unishare/tools/attach.py . "
                 f"--packs ...`.\n{END}")
    f.write_text(replace_block(text, BEGIN, END, block), encoding="utf-8")


def rules_marker(pack):
    return f"<!-- unishare: copy of {pack}/RULES.md. Edit it in the layer, then run attach.py --sync-all. -->\n"


def write_rules(proj, root, packs):
    """Copy each pack's RULES.md to .claude/rules/uni-<pack>.md. Claude Code reads that folder only as real files
    (not through a junction), and @imports outside the project wait for an approval prompt. A file there without
    the marker is the project's own and is never touched."""
    d = proj / ".claude" / "rules"
    wanted = {f"{slug(p)}.md": p for p in packs if (root / p / "RULES.md").exists()}
    def ours(f):
        return f.read_text(encoding="utf-8", errors="replace").startswith("<!-- unishare:")

    for f in d.glob("uni-*.md") if d.is_dir() else []:
        if f.name not in wanted and ours(f):
            f.unlink()
    for name, pack in wanted.items():
        f = d / name
        if f.exists() and not ours(f):
            print(f"  kept project copy: .claude/rules/{name}")
            continue
        d.mkdir(parents=True, exist_ok=True)
        f.write_text(rules_marker(pack) + (root / pack / "RULES.md").read_text(encoding="utf-8"), encoding="utf-8")


def write_gitignore(proj, links):
    f = proj / ".gitignore"
    text = f.read_text(encoding="utf-8") if f.exists() else ""
    block = f"{GBEGIN}\n" + "\n".join(f"/{p}" for p in sorted(links)) + f"\n{GEND}" if links else ""
    out = replace_block(text, GBEGIN, GEND, block)
    if out or f.exists():
        f.write_text(out, encoding="utf-8")


def seed_ledger(proj, root):
    src = root / "core" / "templates" / "ledger"
    if not src.is_dir():
        return
    for t in src.iterdir():
        dst = proj / "ledger" / t.name
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(t, dst)


def register(root, proj, attached):
    """attached.json in the layer lists every attached project, so --sync-all can refresh them."""
    f = root / "attached.json"
    reg = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    reg = [p for p in reg if p != str(proj)] + ([str(proj)] if attached else [])
    f.write_text(json.dumps(sorted(reg), indent=1) + "\n", encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", nargs="?")
    ap.add_argument("--packs", help=f"comma list from {', '.join(PACKS)} (aliases: pstack, ponytail, firecrawl)")
    ap.add_argument("--detach", action="store_true", help="remove every link and the CLAUDE.md block")
    ap.add_argument("--sync-all", action="store_true", help="re-sync every attached project (after adding skills)")
    ap.add_argument("--root", default=str(ROOT), help=argparse.SUPPRESS)
    ap.add_argument("--global-skills", default=str(Path.home() / ".claude" / "skills"), help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    if a.sync_all:
        f = root / "attached.json"
        rc = 0
        for p in json.loads(f.read_text(encoding="utf-8")) if f.exists() else []:
            if (Path(p) / MANIFEST).exists():
                rc |= main([p, "--root", str(root), "--global-skills", a.global_skills])
            else:
                register(root, Path(p), False)
                print(f"dropped from registry, no longer attached: {p}")
        return rc
    if not a.project:
        ap.error("project folder required")
    proj = Path(a.project).resolve()
    if not proj.is_dir():
        print(f"not a folder: {proj}", file=sys.stderr)
        return 2
    # Every write below must land in the project, never in the layer: refuse the layer itself, a folder inside
    # it, and a project whose .claude (or a folder in it) is a link, since writes would pass through it.
    if proj == root or root in proj.parents:
        print(f"refusing: {proj} is the layer or inside it", file=sys.stderr)
        return 2
    claude = proj / ".claude"
    linked = [d for d in [claude, *(claude / k for k in ("skills", "agents", "commands", "rules"))] if is_link(d)]
    if linked:
        print(f"refusing: {linked[0]} is a link; writes would go through it", file=sys.stderr)
        return 2

    mpath = proj / MANIFEST
    try:
        old = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else {}
    except json.JSONDecodeError:
        print(f"unreadable manifest {mpath}; fix or delete it", file=sys.stderr)
        return 2
    # Only links under .claude/ that this tool recorded are ever removed or replaced.
    old_links = {r for r in old.get("links", []) if r.startswith(".claude/") and ".." not in r.split("/")}
    if a.detach:
        if not mpath.exists():
            print(f"not attached: {proj}")
            return 0
        packs = []
    elif a.packs is not None:
        packs = [ALIASES.get(p.strip(), p.strip()) for p in a.packs.split(",") if p.strip()]
        if not packs:
            print("--packs is empty; use --detach to remove the layer", file=sys.stderr)
            return 2
    else:
        packs = old.get("packs") or DEFAULT_PACKS
    bad = [p for p in packs if p not in PACKS or not (root / p).is_dir()]
    if bad:
        print(f"unknown pack(s): {', '.join(bad)}. Packs: {', '.join(PACKS)}", file=sys.stderr)
        return 2
    packs, added = with_dependencies(root, packs)

    want, skipped = plan(root, packs, Path(a.global_skills)) if packs else ({}, [])
    # Drop links this tool made earlier that are no longer wanted. Only links are ever removed.
    for rel in old_links:
        p = proj / rel
        if rel not in want and is_link(p):
            remove_link(p)
    made, conflicts = [], []
    for rel, target in want.items():
        p = proj / rel
        if is_link(p) and Path(os.path.realpath(p)) == Path(os.path.realpath(target)):
            made.append(rel)
            continue
        if is_link(p) and rel in old_links:
            remove_link(p)  # our stale link (the layer moved): replace it
        elif os.path.lexists(p):
            conflicts.append(rel)  # the project's own copy wins
            continue
        make_link(p, target)
        made.append(rel)

    write_claude_md(proj, root, packs)
    write_rules(proj, root, packs)
    write_gitignore(proj, made)
    if packs:
        seed_ledger(proj, root)
        mpath.write_text(json.dumps({
            "layer": str(root), "packs": packs, "links": sorted(made),
            "skills": sorted(r.split("/")[-1] for r in made if r.startswith(".claude/skills/")),
        }, indent=1) + "\n", encoding="utf-8")
    elif mpath.exists():
        mpath.unlink()
    register(root, proj, bool(packs))

    n_sk = sum(r.startswith(".claude/skills/") for r in made)
    print(f"{'detached' if a.detach else 'attached ' + ', '.join(packs)}: {n_sk} skills, "
          f"{sum(r.startswith('.claude/agents/') for r in made)} agent folders -> {proj}")
    for d in added:
        print(f"  added pack: {d}")
    for c in conflicts:
        print(f"  kept project copy: {c}")
    for s in skipped:
        print(f"  skipped global: {s}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
