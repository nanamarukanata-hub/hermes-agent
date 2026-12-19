import json
import os
import tempfile
import unittest
from pathlib import Path

from omega_agent_tools.core import Skill, SkillError, export, inspect, resolve, snapshot, verify
from omega_agent_tools.cli import main


class SkillsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "skills"
        self.root.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def skill(self, name, depends=""):
        path = self.root / name
        path.mkdir()
        (path / "SKILL.md").write_text(
            f'---\nname: {name}\ndescription: Example skill\nmetadata:\n  omega-depends: "{depends}"\n---\n# Example\n',
            encoding="utf-8")
        return path

    def test_order(self):
        self.skill("a", "z")
        self.skill("z")
        self.assertEqual(resolve(inspect(self.root)), ["z", "a"])

    def test_missing(self):
        self.skill("a", "b")
        with self.assertRaises(SkillError):
            resolve(inspect(self.root))

    def test_cycle(self):
        self.skill("a", "b")
        self.skill("b", "a")
        with self.assertRaises(SkillError):
            resolve(inspect(self.root))

    def test_modified_resource(self):
        folder = self.skill("a")
        lock = snapshot(inspect(self.root))
        (folder / "guide.md").write_text("new")
        self.assertFalse(verify(inspect(self.root), lock))

    def test_export_and_no_overwrite(self):
        folder = self.skill("a")
        (folder / "test.py").write_text("raise RuntimeError('never run')")
        data = inspect(self.root)
        self.assertTrue(data["a"].warnings)
        dest = self.root.parent / "v1"
        export(data, dest)
        self.assertTrue(verify(inspect(dest), json.loads((dest / "omega.lock.json").read_text())))
        with self.assertRaises(SkillError):
            export(data, dest)

    def test_symlink(self):
        folder = self.skill("a")
        try:
            (folder / "alias.md").symlink_to(folder / "SKILL.md")
        except OSError as exc:
            if os.name == "nt" and getattr(exc, "winerror", None) in (5, 1314):
                self.skipTest("Runner lacks Windows symlink creation privilege")
            raise
        with self.assertRaises(SkillError):
            inspect(self.root)

    def test_hidden_resource(self):
        folder = self.skill("a")
        (folder / ".env").write_text("example")
        with self.assertRaises(SkillError):
            inspect(self.root)

    def test_duplicate_keys(self):
        folder = self.skill("a")
        (folder / "SKILL.md").write_text("---\nname: a\nname: b\ndescription: test\n---\n")
        with self.assertRaises(SkillError):
            inspect(self.root)

    def test_alias_rejected(self):
        folder = self.skill("a")
        (folder / "SKILL.md").write_text("---\nname: a\ndescription: &x hi\nmetadata: *x\n---\n")
        with self.assertRaises(SkillError):
            inspect(self.root)

    def test_name_mismatch(self):
        folder = self.skill("a")
        (folder / "SKILL.md").write_text("---\nname: b\ndescription: Test\n---\n")
        with self.assertRaises(SkillError):
            inspect(self.root)

    def test_sdk_unsafe_export_path(self):
        forged = Skill("a", "test", (), {"../../outside.md": b"test"}, ())
        dest = self.root.parent / "v1"
        with self.assertRaises(SkillError):
            export({"a": forged}, dest)
        self.assertFalse(dest.exists())
        self.assertFalse((self.root.parent / "outside.md").exists())

    def test_cli_failure(self):
        self.skill("a", "missing")
        self.assertEqual(main(["audit", str(self.root)]), 1)


if __name__ == "__main__":
    unittest.main()
