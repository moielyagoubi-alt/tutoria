import unittest

from tests.support import CTX
from config import MODE_CORRIGER, MODE_DISCUTER, MODE_EXERCICES, MODE_QCM, MODE_RESUMER
from prompts import StudyContext, build_system_prompt, build_user_prompt, clean_label


class PromptTests(unittest.TestCase):
    def test_system_prompt_contains_context_and_pedagogical_rules(self):
        prompt = build_system_prompt(StudyContext("Droit", "Master 1"))
        for expected in ("Droit", "Master 1", "français", "N’invente jamais", "LaTeX"):
            self.assertIn(expected, prompt)

    def test_discuter_sends_the_question_unchanged(self):
        self.assertEqual(build_user_prompt(MODE_DISCUTER, "  Qu’est-ce qu’un pointeur ?  ", CTX), "Qu’est-ce qu’un pointeur ?")

    def test_each_mode_has_its_own_instructions(self):
        text = "contenu de l’étudiant"
        expectations = {
            MODE_RESUMER: ("[MODE RÉSUMÉ]", "Idée centrale", "Notions clés"),
            MODE_EXERCICES: ("[MODE EXERCICES]", "3 exercices", "PAS les corrigés"),
            MODE_CORRIGER: ("[MODE CORRECTION]", "Note indicative", "Version corrigée"),
            MODE_QCM: ("[MODE QCM]", "bonne_reponse", "JSON"),
        }
        for mode, markers in expectations.items():
            with self.subTest(mode=mode):
                prompt = build_user_prompt(mode, text, CTX)
                self.assertIn(text, prompt)
                self.assertIn("Informatique", prompt)
                for marker in markers:
                    self.assertIn(marker, prompt)

    def test_quiz_prompt_uses_requested_number_of_questions(self):
        self.assertIn("QCM de 7 questions", build_user_prompt(MODE_QCM, "les arbres", CTX, n_questions=7))

    def test_braces_in_student_text_are_preserved(self):
        self.assertIn("{a, b}", build_user_prompt(MODE_RESUMER, "E = {a, b} et f(x) = {x}", CTX))

    def test_unknown_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            build_user_prompt("inconnu", "x", CTX)

    def test_clean_label_is_single_line_and_bounded(self):
        self.assertEqual(clean_label("  Socio\nlogie   urbaine "), "Socio logie urbaine")
        self.assertEqual(len(clean_label("x" * 500)), 60)
        self.assertEqual(clean_label(None), "")


if __name__ == "__main__":
    unittest.main()
