import contextlib
import io
import tempfile
import unittest
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

from llm_model_lock import cli, providers
from llm_model_lock.lockfile import Entry, read
from llm_model_lock.providers import LookupFailed, resolve

TODAY = date(2026, 12, 12)
KEYS = {"ANTHROPIC_API_KEY": "secret-a", "OPENAI_API_KEY": "secret-o", "GOOGLE_API_KEY": "secret-g"}


class Resolve(unittest.TestCase):
    def ask(self, key, answer):
        calls = []

        def fake(url, headers):
            calls.append((url, headers))
            return answer

        return resolve(key, TODAY, KEYS, fake), calls[0]

    def test_anthropic_alias_and_date(self):
        entry, (url, headers) = self.ask(
            "anthropic:claude-haiku-4-5", {"id": "claude-haiku-4-5-20251001", "retires_at": "2027-05-01T00:00:00Z"}
        )
        self.assertEqual(entry, Entry("claude-haiku-4-5-20251001", "2027-05-01", "2026-12-12"))
        self.assertEqual(headers["x-api-key"], "secret-a")
        self.assertNotIn("secret", url)

    def test_openai_dates(self):
        for value, expected in (("2027-01-14", "2027-01-14"), (1799884800, "2027-01-14"), (None, None), ("soon", None)):
            entry, _ = self.ask("openai:gpt-4.1", {"id": "gpt-4.1", "shutdown_date": value})
            self.assertEqual(entry.retires_at, expected)

    def test_gemini_version(self):
        entry, (url, _) = self.ask("gemini:gemini-flash-latest", {"displayName": "Flash", "version": "3"})
        self.assertEqual(entry.resolved, "Flash 3")
        self.assertNotIn("secret", url)

    def test_gone(self):
        self.assertIsNone(self.ask("openai:o3", None)[0])
        self.assertIsNone(self.ask("anthropic:claude-2", {"id": "claude-2", "lifecycle": "retired"})[0])

    def test_missing_key(self):
        with self.assertRaisesRegex(LookupFailed, "OPENAI_API_KEY"):
            resolve("openai:o3", TODAY, {})


class Fetch(unittest.TestCase):
    def answer(self, *codes):
        errors = [HTTPError("u", code, "no", {"Retry-After": "0"}, None) for code in codes]
        with mock.patch.object(providers, "urlopen", side_effect=errors) as opened, mock.patch("time.sleep"):
            try:
                return providers.fetch("https://x", {"Authorization": "secret"}), opened.call_count
            except LookupFailed as error:
                self.assertNotIn("secret", str(error))
                return str(error), opened.call_count

    def test_errors(self):
        self.assertEqual(self.answer(404), (None, 1))
        self.assertEqual(self.answer(401), ("the API key was refused", 1))
        self.assertEqual(self.answer(429, 503, 500), ("HTTP 500", 3))


class Cli(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "app.py").write_text("'gpt-4.1'")

    def run_cli(self, *argv, answer=None):
        with mock.patch.object(cli, "resolve", side_effect=answer), contextlib.redirect_stdout(io.StringIO()) as out:
            with contextlib.redirect_stderr(io.StringIO()):
                return cli.main([argv[0], str(self.root), *argv[1:]]), out.getvalue()

    def test_lock_then_check(self):
        far = (datetime.now(UTC).date() + timedelta(days=400)).isoformat()
        soon = (datetime.now(UTC).date() + timedelta(days=5)).isoformat()
        self.assertEqual(self.run_cli("check")[0], 2)
        self.assertEqual(self.run_cli("lock", answer=[Entry("gpt-4.1", far, "")])[0], 0)
        self.assertEqual(self.run_cli("check"), (0, "ok: 1 model(s)\n"))
        self.assertEqual(self.run_cli("lock")[0], 0)  # known IDs are not asked again
        code, out = self.run_cli("check", "--online", "--format", "github", answer=[Entry("gpt-4.1-b", soon, "")])
        self.assertEqual(code, 1)
        self.assertIn("::error::openai:gpt-4.1: now points to gpt-4.1-b", out)
        self.assertIn("in 5 days", out)

    def test_failed_lookup_is_not_a_missing_model(self):
        self.assertEqual(self.run_cli("lock", answer=[LookupFailed("offline")])[0], 3)
        self.assertEqual(read(self.root / "llm.lock"), {})

    def test_model_that_is_gone(self):
        self.assertEqual(self.run_cli("lock", answer=[None])[0], 1)


if __name__ == "__main__":
    unittest.main()
