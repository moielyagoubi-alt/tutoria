import re
import unittest
from pathlib import Path

from tests.support import FAKE_KEY
from security import MASK, redact, verify_access_code

ROOT = Path(__file__).resolve().parents[1]
KEY_PATTERN = re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")
SKIPPED_DIRS = {".git", "__pycache__", ".venv", "venv", "env", ".pytest_cache", "node_modules"}
PRIVATE_FILES = {".env", "secrets.toml"}  # fichiers locaux, ignorés par Git (vérifié plus bas)


def public_files():
    for path in ROOT.rglob("*"):
        if path.is_file() and not (set(path.relative_to(ROOT).parts) & SKIPPED_DIRS) and path.name not in PRIVATE_FILES:
            yield path


class RedactionTests(unittest.TestCase):
    def test_exact_secrets_and_key_patterns_are_masked(self):
        self.assertEqual(redact(f"clé={FAKE_KEY}", FAKE_KEY), f"clé={MASK}")
        self.assertNotIn("sk-" + "ant-api03-ABCDEFG", redact("sk-" + "ant-api03-ABCDEFG1234"))

    def test_short_or_empty_secrets_do_not_mangle_text(self):
        self.assertEqual(redact("abc abc", "abc", None, ""), "abc abc")


class AccessCodeTests(unittest.TestCase):
    def test_access_codes(self):
        self.assertTrue(verify_access_code(None, None))        # application ouverte
        self.assertTrue(verify_access_code("", ""))
        self.assertTrue(verify_access_code("secret-é", "secret-é"))
        self.assertFalse(verify_access_code("faux", "secret"))
        self.assertFalse(verify_access_code(None, "secret"))
        self.assertFalse(verify_access_code("", "secret"))


class RepositoryHygieneTests(unittest.TestCase):
    def test_no_api_key_anywhere_in_public_files(self):
        offenders = []
        for path in public_files():
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            if KEY_PATTERN.search(text):
                offenders.append(str(path.relative_to(ROOT)))
        self.assertEqual(offenders, [])

    def test_gitignore_protects_secret_files(self):
        lines = {line.strip() for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()}
        self.assertIn(".env", lines)
        self.assertIn(".streamlit/secrets.toml", lines)
        self.assertNotIn(".env.example", lines)

    def test_example_files_exist_and_contain_only_placeholders(self):
        for name in (".env.example", ".streamlit/secrets.toml.example"):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn("votre-cle-api-ici", text, name)
            self.assertIsNone(KEY_PATTERN.search(text), name)

    def test_source_code_never_prints_or_logs_the_key(self):
        risky = re.compile(r"(print|logger\.\w+|logging\.\w+|st\.\w+)\(.*\bapi_key\b")
        for path in ROOT.glob("*.py"):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                self.assertIsNone(risky.search(line), f"{path.name}:{number}")

    def test_the_interface_layer_never_touches_the_key(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertNotIn(".api_key", source)  # app.py n'utilise que Settings.has_api_key

    def test_key_is_only_read_in_config_and_used_in_chatbot(self):
        offenders = [p.name for p in ROOT.glob("*.py") if "ANTHROPIC_API_KEY" in p.read_text(encoding="utf-8")
                     and p.name not in {"config.py", "app.py", "chatbot.py"}]
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
