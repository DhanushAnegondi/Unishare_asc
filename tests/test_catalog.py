"""catalog.py: the checks that keep the layer loadable, against a throwaway layer."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import catalog  # noqa: E402


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def skill(root, pack, name, desc="does a thing. Use when testing.", fm_name=None):
    write(root / pack / "skills" / name / "SKILL.md", f"---\nname: {fm_name or name}\ndescription: {desc}\n---\n")


class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_clean_layer_passes_and_lists_items(self):
        skill(self.root, "core", "apiv-method")
        write(self.root / "de" / "agents" / "sql-agent.md", "---\nname: sql-agent\ndescription: writes SQL.\n---\n")
        items, errors = catalog.scan(self.root)
        self.assertEqual(errors, [])
        self.assertEqual(sorted((i["pack"], i["kind"], i["name"]) for i in items),
                         [("core", "skill", "apiv-method"), ("de", "agent", "sql-agent")])

    def test_duplicate_skill_name_across_packs_fails(self):
        skill(self.root, "core", "stack-diagram")
        skill(self.root, "design", "stack-diagram")
        _, errors = catalog.scan(self.root)
        self.assertEqual(len(errors), 1)
        self.assertIn("stack-diagram", errors[0])

    def test_duplicate_agent_name_fails(self):
        write(self.root / "core" / "agents" / "scribe.md", "---\nname: scribe\ndescription: a.\n---\n")
        write(self.root / "ai" / "agents" / "scribe.md", "---\nname: scribe\ndescription: b.\n---\n")
        _, errors = catalog.scan(self.root)
        self.assertEqual(errors, ["ai/agents/scribe: agent name 'scribe' also in core"])

    def test_missing_description_fails(self):
        write(self.root / "core" / "skills" / "x" / "SKILL.md", "---\nname: x\n---\n")
        _, errors = catalog.scan(self.root)
        self.assertTrue(any("description" in e for e in errors))

    def test_frontmatter_name_must_match_folder(self):
        skill(self.root, "ai", "ml-testing", fm_name="testing")
        _, errors = catalog.scan(self.root)
        self.assertTrue(any("ml-testing" in e for e in errors))

    def test_folded_description_is_read(self):
        write(self.root / "core" / "skills" / "p" / "SKILL.md",
              "---\nname: p\ndescription: >\n  first line\n  second line\nlicense: MIT\n---\n")
        items, errors = catalog.scan(self.root)
        self.assertEqual(errors, [])
        self.assertEqual(items[0]["description"], "first line second line")

    def test_vendor_packs_are_found(self):
        skill(self.root, "vendor/pstack", "why")
        items, _ = catalog.scan(self.root)
        self.assertEqual(items[0]["pack"], "vendor/pstack")


if __name__ == "__main__":
    unittest.main()
