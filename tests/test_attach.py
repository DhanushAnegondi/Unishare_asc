"""attach.py against a throwaway layer and project. Expected values are written out by hand, not computed by attach."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))
import attach  # noqa: E402


def skill(root, pack, name):
    d = root / pack / "skills" / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: test skill {name}.\n---\nbody\n", encoding="utf-8")


def agent(root, pack, name):
    d = root / pack / "agents"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.md").write_text(f"---\nname: {name}\ndescription: test agent.\n---\n", encoding="utf-8")


class AttachTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.layer = self.tmp / "layer"
        skill(self.layer, "core", "apiv-method")
        skill(self.layer, "core", "tdd")  # same name as a global skill below
        skill(self.layer, "de", "sql-standards")
        skill(self.layer, "design", "stack-diagram")
        agent(self.layer, "core", "scribe")
        for p in ("core", "de", "design"):
            (self.layer / p / "RULES.md").write_text(f"# {p} rules\n", encoding="utf-8")
        tpl = self.layer / "core" / "templates"
        (tpl / "ledger").mkdir(parents=True)
        (tpl / "CLAUDE.md").write_text("# Project\n", encoding="utf-8")
        for f in ("STATE.md", "reviewer-brief.md", "lessons.md"):
            (tpl / "ledger" / f).write_text(f"# {f}\n", encoding="utf-8")
        self.globals = self.tmp / "global-skills"
        (self.globals / "tdd").mkdir(parents=True)
        self.proj = self.tmp / "proj"
        self.proj.mkdir()

    def tearDown(self):
        # Remove links before rmtree, top-down without following any, so nothing walks into the layer.
        for root, dirs, _ in os.walk(self.tmp):
            for d in list(dirs):
                if attach.is_link(Path(root) / d):
                    attach.remove_link(Path(root) / d)
                    dirs.remove(d)
        shutil.rmtree(self.tmp)

    def layer_files(self):
        return sorted(str(p.relative_to(self.layer)) for p in self.layer.rglob("*"))

    def run_attach(self, *args):
        return attach.main([str(self.proj), "--root", str(self.layer), "--global-skills", str(self.globals), *args])

    def test_links_skills_agents_and_layer(self):
        self.assertEqual(self.run_attach("--packs", "core,de"), 0)
        s = self.proj / ".claude" / "skills"
        self.assertTrue(attach.is_link(s / "apiv-method"))
        self.assertTrue(attach.is_link(s / "sql-standards"))
        self.assertTrue((s / "apiv-method" / "SKILL.md").is_file())
        self.assertFalse((s / "stack-diagram").exists())  # design not requested
        self.assertFalse((s / "tdd").exists())  # global skill of that name wins, no duplicate
        self.assertTrue(attach.is_link(self.proj / ".claude" / "agents" / "uni-core"))
        self.assertTrue((self.proj / ".claude" / "agents" / "uni-core" / "scribe.md").is_file())
        self.assertTrue((self.proj / ".claude" / "unishare" / "core" / "RULES.md").is_file())

    def test_rules_are_real_files_in_claude_rules_and_manifest(self):
        # Claude Code loads .claude/rules/*.md only as real files: not through a junction, and @imports that
        # resolve outside the project wait for an approval prompt. So rules are copies, refreshed on sync.
        self.run_attach("--packs", "core,de")
        rules = self.proj / ".claude" / "rules"
        self.assertFalse(attach.is_link(rules / "uni-de.md"))
        self.assertIn("# de rules\n", (rules / "uni-de.md").read_text(encoding="utf-8"))
        self.assertIn("# core rules\n", (rules / "uni-core.md").read_text(encoding="utf-8"))
        self.assertFalse((rules / "uni-design.md").exists())
        self.assertNotIn("@.claude/unishare", (self.proj / "CLAUDE.md").read_text(encoding="utf-8"))
        m = json.loads((self.proj / ".claude" / "unishare.json").read_text(encoding="utf-8"))
        self.assertEqual(m["packs"], ["core", "de"])
        self.assertEqual(sorted(m["skills"]), ["apiv-method", "sql-standards"])
        self.assertIn(".claude/unishare", (self.proj / ".gitignore").read_text(encoding="utf-8"))

    def test_seeds_ledger_only_when_missing(self):
        self.run_attach("--packs", "core")
        self.assertEqual((self.proj / "ledger" / "STATE.md").read_text(encoding="utf-8"), "# STATE.md\n")
        (self.proj / "ledger" / "STATE.md").write_text("mine\n", encoding="utf-8")
        self.run_attach("--packs", "core")
        self.assertEqual((self.proj / "ledger" / "STATE.md").read_text(encoding="utf-8"), "mine\n")

    def test_rerun_is_idempotent_and_keeps_user_text(self):
        (self.proj / "CLAUDE.md").write_text("# My project\n\nkeep me\n", encoding="utf-8")
        self.run_attach("--packs", "core")
        self.run_attach("--packs", "core")
        text = (self.proj / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertEqual(text.count("unishare:begin"), 1)
        self.assertIn("keep me", text)

    def test_never_replaces_a_project_skill(self):
        own = self.proj / ".claude" / "skills" / "apiv-method"
        own.mkdir(parents=True)
        (own / "SKILL.md").write_text("project copy\n", encoding="utf-8")
        self.run_attach("--packs", "core")
        self.assertFalse(attach.is_link(own))
        self.assertEqual((own / "SKILL.md").read_text(encoding="utf-8"), "project copy\n")

    def test_sync_drops_links_for_removed_pack(self):
        self.run_attach("--packs", "core,de")
        self.run_attach("--packs", "core")
        self.assertFalse(os.path.lexists(self.proj / ".claude" / "skills" / "sql-standards"))
        self.assertFalse((self.proj / ".claude" / "rules" / "uni-de.md").exists())

    def test_sync_refreshes_rules_but_keeps_a_project_rules_file(self):
        rules = self.proj / ".claude" / "rules"
        rules.mkdir(parents=True)
        (rules / "uni-de.md").write_text("project's own\n", encoding="utf-8")
        self.run_attach("--packs", "core,de")
        (self.layer / "core" / "RULES.md").write_text("# core rules v2\n", encoding="utf-8")
        attach.main(["--sync-all", "--root", str(self.layer), "--global-skills", str(self.globals)])
        self.assertIn("# core rules v2\n", (rules / "uni-core.md").read_text(encoding="utf-8"))
        self.assertEqual((rules / "uni-de.md").read_text(encoding="utf-8"), "project's own\n")

    def test_detach_removes_links_not_layer(self):
        self.run_attach("--packs", "core,de")
        self.assertEqual(self.run_attach("--detach"), 0)
        self.assertFalse(os.path.lexists(self.proj / ".claude" / "skills" / "apiv-method"))
        self.assertFalse(os.path.lexists(self.proj / ".claude" / "unishare"))
        self.assertNotIn("unishare:begin", (self.proj / "CLAUDE.md").read_text(encoding="utf-8"))
        self.assertFalse((self.proj / ".claude" / "rules" / "uni-core.md").exists())
        # the layer itself is untouched
        self.assertTrue((self.layer / "core" / "skills" / "apiv-method" / "SKILL.md").is_file())
        self.assertTrue((self.layer / "core" / "agents" / "scribe.md").is_file())

    def test_sync_all_links_a_skill_added_to_the_layer_later(self):
        self.run_attach("--packs", "core")
        skill(self.layer, "core", "new-skill")
        self.assertEqual(attach.main(["--sync-all", "--root", str(self.layer),
                                      "--global-skills", str(self.globals)]), 0)
        self.assertTrue(attach.is_link(self.proj / ".claude" / "skills" / "new-skill"))

    def test_detach_unregisters_project(self):
        self.run_attach("--packs", "core")
        self.run_attach("--detach")
        reg = json.loads((self.layer / "attached.json").read_text(encoding="utf-8"))
        self.assertEqual(reg, [])

    def test_pulls_in_pack_an_agent_preloads_from(self):
        skill(self.layer, "vendor/ponytail", "ponytail-review")
        (self.layer / "core" / "agents" / "code-reviewer.md").write_text(
            "---\nname: code-reviewer\ndescription: reviews.\nskills:\n  - apiv-method\n  - ponytail-review\n---\n",
            encoding="utf-8")
        self.run_attach("--packs", "core")
        self.assertTrue(attach.is_link(self.proj / ".claude" / "skills" / "ponytail-review"))
        m = json.loads((self.proj / ".claude" / "unishare.json").read_text(encoding="utf-8"))
        self.assertEqual(m["packs"], ["core", "vendor/ponytail"])

    def test_refuses_the_layer_itself_and_folders_inside_it(self):
        before = self.layer_files()
        inner = self.layer / "de" / "proj"
        inner.mkdir()
        before = self.layer_files()
        for target in (self.layer, inner):
            self.assertEqual(attach.main([str(target), "--root", str(self.layer), "--packs", "core"]), 2)
        self.assertEqual(self.layer_files(), before)

    def test_refuses_a_project_whose_claude_folder_is_a_link(self):
        (self.proj / ".claude").mkdir()
        attach.make_link(self.proj / ".claude" / "skills", self.layer / "core" / "skills")
        before = self.layer_files()
        self.assertEqual(self.run_attach("--packs", "core"), 2)
        self.assertEqual(self.layer_files(), before)

    def test_keeps_a_user_made_link_of_the_same_name(self):
        elsewhere = self.tmp / "elsewhere"
        (elsewhere).mkdir()
        (elsewhere / "SKILL.md").write_text("mine\n", encoding="utf-8")
        attach.make_link(self.proj / ".claude" / "skills" / "apiv-method", elsewhere)
        self.run_attach("--packs", "core")
        self.assertEqual((self.proj / ".claude" / "skills" / "apiv-method" / "SKILL.md").read_text(encoding="utf-8"),
                         "mine\n")

    def test_manifest_paths_outside_claude_are_ignored(self):
        outside = self.tmp / "outside-link"
        attach.make_link(outside, self.layer / "core")
        self.run_attach("--packs", "core")
        mpath = self.proj / ".claude" / "unishare.json"
        m = json.loads(mpath.read_text(encoding="utf-8"))
        m["links"] += ["../outside-link", str(outside)]
        mpath.write_text(json.dumps(m), encoding="utf-8")
        self.run_attach("--packs", "core")
        self.assertTrue(attach.is_link(outside))

    def test_detach_on_unattached_project_changes_nothing(self):
        self.assertEqual(self.run_attach("--detach"), 0)
        self.assertEqual(list(self.proj.iterdir()), [])

    def test_stray_begin_marker_never_eats_user_text(self):
        self.run_attach("--packs", "core")
        f = self.proj / "CLAUDE.md"
        f.write_text("<!-- unishare:begin -->\nIMPORTANT USER TEXT\n" + f.read_text(encoding="utf-8"), encoding="utf-8")
        self.run_attach("--packs", "core")
        self.assertIn("IMPORTANT USER TEXT", (self.proj / "CLAUDE.md").read_text(encoding="utf-8"))

    def test_sync_all_prunes_deleted_projects(self):
        self.run_attach("--packs", "core")
        gone = self.tmp / "gone"
        reg = self.layer / "attached.json"
        reg.write_text(json.dumps([str(self.proj), str(gone)]), encoding="utf-8")
        attach.main(["--sync-all", "--root", str(self.layer), "--global-skills", str(self.globals)])
        self.assertEqual(json.loads(reg.read_text(encoding="utf-8")), [str(self.proj)])

    def test_preloads_reads_inline_flow_and_yaml_lists(self):
        f = self.tmp / "a.md"
        for fm, want in (("skills: a, b", ["a", "b"]), ("skills: [a, b]", ["a", "b"]),
                         ("skills:\n  - a\n  - b\nmodel: x", ["a", "b"])):
            f.write_text(f"---\nname: a\n{fm}\n---\n", encoding="utf-8")
            self.assertEqual(attach.preloads(f), want, fm)

    def test_empty_pack_list_is_an_error(self):
        self.run_attach("--packs", "core")
        self.assertEqual(self.run_attach("--packs", ","), 2)
        self.assertTrue(attach.is_link(self.proj / ".claude" / "skills" / "apiv-method"))

    def test_unknown_pack_fails_without_changes(self):
        self.assertNotEqual(self.run_attach("--packs", "core,nope"), 0)
        self.assertFalse((self.proj / ".claude").exists())

    def test_cli_entry_point(self):
        r = subprocess.run([sys.executable, str(TOOLS / "attach.py"), str(self.proj), "--root", str(self.layer),
                            "--global-skills", str(self.globals), "--packs", "design"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(attach.is_link(self.proj / ".claude" / "skills" / "stack-diagram"))


if __name__ == "__main__":
    unittest.main()
