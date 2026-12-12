import tempfile
import unittest
from datetime import date
from pathlib import Path

from llm_model_lock.checker import check, compare
from llm_model_lock.lockfile import Entry, read, write
from llm_model_lock.scanner import scan

TODAY = date(2026, 12, 12)


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


class Scan(Folder):
    def test_finds_quoted_ids_only(self):
        self.put("app.py", "a = 'gpt-4.1'\nb = \"anthropic/claude-haiku-4-5\"\n# use o3 here\nc = 'models/gemini-flash-latest'")
        self.put("web/x.ts", "const m = `gpt-4.1`; const n = 'o3'; const no = 'gemini-cli'; const c = 'claude-code'")
        self.put("node_modules/y.js", "'gpt-5'")
        self.assertEqual(scan(self.root), {
            "anthropic:claude-haiku-4-5": ["app.py"],
            "gemini:gemini-flash-latest": ["app.py"],
            "openai:gpt-4.1": ["app.py", "web/x.ts"],
            "openai:o3": ["web/x.ts"],
        })

    def test_exclude_and_ignore(self):
        self.put("tests/a.py", "'gpt-4.1'")
        self.put("b.py", "'o3'")
        self.assertEqual(scan(self.root, ["tests/*"], ["o3"]), {})


class Lockfile(Folder):
    def test_round_trip(self):
        entries = {"openai:o3": Entry("o3", "2026-12-11", "2026-12-12"), "gemini:x": Entry("x", None, "2026-12-12")}
        write(self.root / "llm.lock", entries)
        self.assertEqual(read(self.root / "llm.lock"), entries)
        self.assertEqual([p.name for p in self.root.iterdir()], ["llm.lock"])

    def test_damaged_files(self):
        for text in ("{", "[]", '{"version": 2}', '{"version": 1, "models": {"a": {}}}',
                     '{"version":1,"models":{"a":{"resolved":"a","retires_at":"soon","checked_at":""}}}'):
            self.put("llm.lock", text)
            with self.assertRaises(ValueError):
                read(self.root / "llm.lock")


class Check(unittest.TestCase):
    def levels(self, retires_at):
        return [f.level for f in check(["m"], {"m": Entry("m", retires_at, "2026-12-01")}, TODAY)]

    def test_retirement_windows(self):
        self.assertEqual(self.levels(None), [])
        self.assertEqual(self.levels("2027-06-01"), [])
        self.assertEqual(self.levels("2027-03-12"), ["warning"])
        self.assertEqual(self.levels("2027-01-11"), ["error"])
        self.assertEqual(self.levels("2026-12-11"), ["error"])

    def test_unlocked_and_stale(self):
        found = check(["new"], {"old": Entry("old", None, "2026-12-01")}, TODAY)
        self.assertEqual([(f.level, f.model) for f in found], [("error", "new"), ("warning", "old")])

    def test_compare(self):
        locked = {"a": Entry("a-1", None, ""), "b": Entry("b", None, "")}
        found = compare(locked, {"a": Entry("a-2", None, ""), "b": None})
        self.assertEqual([f.message for f in found],
                         ["now points to a-2, it was a-1", "the provider no longer serves this model"])


if __name__ == "__main__":
    unittest.main()
