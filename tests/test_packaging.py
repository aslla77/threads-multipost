import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL_DIR = os.path.join(ROOT, "skills", "threads-multipost")
SKILL_MD = os.path.join(SKILL_DIR, "SKILL.md")
REFERENCE_DIR = os.path.join(SKILL_DIR, "reference")
MANIFESTS = (
    os.path.join(ROOT, ".claude-plugin", "marketplace.json"),
    os.path.join(ROOT, ".claude-plugin", "plugin.json"),
    os.path.join(ROOT, ".codex-plugin", "plugin.json"),
)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise AssertionError("SKILL.md has no frontmatter")
    return [line for line in m.group(1).split("\n") if line.strip()]


class PackagingTest(unittest.TestCase):
    def test_skill_frontmatter_two_fields(self):
        lines = frontmatter(read(SKILL_MD))
        self.assertEqual([l.split(":", 1)[0] for l in lines], ["name", "description"])
        self.assertEqual(lines[0], "name: threads-multipost")
        self.assertTrue(lines[1].split(":", 1)[1].strip())

    def test_manifests_are_valid_json(self):
        for path in MANIFESTS:
            with self.subTest(path=os.path.relpath(path, ROOT)):
                data = json.loads(read(path))
                self.assertEqual(data["name"], "threads-multipost")
        plugin = json.loads(read(MANIFESTS[1]))
        codex = json.loads(read(MANIFESTS[2]))
        for data in (plugin, codex):
            self.assertEqual(data["version"], "2.0.0")
            self.assertEqual(data["license"], "MIT")
            self.assertEqual(data["author"], {"name": "Aslla Soft"})
        market = json.loads(read(MANIFESTS[0]))
        self.assertEqual(market["owner"], {"name": "Aslla Soft"})
        self.assertEqual([(p["name"], p["source"]) for p in market["plugins"]], [("threads-multipost", "./")])

    def test_skill_has_no_absolute_home_path(self):
        files = [SKILL_MD] + [os.path.join(REFERENCE_DIR, n) for n in sorted(os.listdir(REFERENCE_DIR))]
        self.assertGreaterEqual(len(files), 3)
        for path in files:
            with self.subTest(path=os.path.relpath(path, ROOT)):
                self.assertIsNone(re.search(r"/(Users|home)/", read(path)))

    def test_license_holder(self):
        text = read(os.path.join(ROOT, "LICENSE"))
        self.assertTrue(text.startswith("MIT License"))
        self.assertIn("Copyright (c) 2026 Aslla Soft", text)


if __name__ == "__main__":
    unittest.main()
