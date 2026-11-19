import unittest

from tests.support import FAKE_KEY
from config import DEFAULT_MODEL, DISCIPLINES, MODES, load_settings


class ConfigTests(unittest.TestCase):
    def test_defaults_without_any_source(self):
        s = load_settings(secrets={}, env={})
        self.assertFalse(s.has_api_key)
        self.assertEqual(s.model, DEFAULT_MODEL)
        self.assertEqual((s.max_tokens, s.history_limit, s.quiz_questions), (1500, 20, 5))

    def test_secrets_take_priority_over_environment(self):
        s = load_settings(secrets={"ANTHROPIC_API_KEY": FAKE_KEY}, env={"ANTHROPIC_API_KEY": "sk-" + "ant-autre-cle-123456"})
        self.assertEqual(s.api_key, FAKE_KEY)

    def test_environment_is_used_when_secrets_are_empty(self):
        s = load_settings(secrets={"ANTHROPIC_API_KEY": ""}, env={"ANTHROPIC_API_KEY": FAKE_KEY})
        self.assertEqual(s.api_key, FAKE_KEY)

    def test_blank_or_placeholder_key_counts_as_missing(self):
        for value in ("", "   ", "votre-cle-api-ici", "REMPLACER_MOI"):
            with self.subTest(value=value):
                self.assertFalse(load_settings(secrets={}, env={"ANTHROPIC_API_KEY": value}).has_api_key)

    def test_model_is_configurable_without_touching_the_code(self):
        self.assertEqual(load_settings(secrets={}, env={"ANTHROPIC_MODEL": "autre-modele"}).model, "autre-modele")

    def test_invalid_numbers_fall_back_to_defaults(self):
        for bad in ("abc", "-5", "0", ""):
            with self.subTest(bad=bad):
                self.assertEqual(load_settings(secrets={}, env={"TUTORIA_MAX_TOKENS": bad}).max_tokens, 1500)
        self.assertEqual(load_settings(secrets={}, env={"TUTORIA_MAX_TOKENS": "800"}).max_tokens, 800)

    def test_secrets_never_appear_in_repr(self):
        s = load_settings(secrets={"ANTHROPIC_API_KEY": FAKE_KEY, "TUTORIA_ACCESS_CODE": "code-secret-42"}, env={})
        text = repr(s)
        self.assertNotIn(FAKE_KEY, text)
        self.assertNotIn("code-secret-42", text)

    def test_nested_streamlit_sections_do_not_break_loading(self):
        s = load_settings(secrets={"autre_section": {"a": 1}, "ANTHROPIC_API_KEY": FAKE_KEY}, env={})
        self.assertTrue(s.has_api_key)

    def test_required_disciplines_and_modes_are_present(self):
        required = {"Informatique", "Mathématiques", "Physique", "Chimie", "Économie", "Gestion", "Droit",
                    "Biologie", "Langues", "Autres disciplines"}
        self.assertTrue(required.issubset(set(DISCIPLINES)))
        self.assertEqual(list(MODES), ["discuter", "resumer", "exercices", "qcm", "corriger"])


if __name__ == "__main__":
    unittest.main()
