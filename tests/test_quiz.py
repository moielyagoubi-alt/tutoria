import json
import random
import unittest

from tests import support  # noqa: F401
from tests.support import quiz_json
from quiz import (QuizFormatError, QuizSession, context_summary, explanation_request, parse_quiz, score_quiz,
                  shuffle_options)


def valid_question(i=0, **over):
    q = {"question": f"Q{i} ?", "options": [f"a{i}", f"b{i}", f"c{i}", f"d{i}"], "bonne_reponse": 1, "explication": "e"}
    q.update(over)
    return q


def raw(*questions, title="T"):
    return json.dumps({"titre": title, "questions": list(questions)})


class ParseQuizTests(unittest.TestCase):
    def test_valid_quiz_is_parsed(self):
        quiz = parse_quiz(quiz_json(5, "Mon QCM"))
        self.assertEqual((quiz.title, len(quiz.questions)), ("Mon QCM", 5))
        self.assertEqual(quiz.questions[2].answer, 2)
        self.assertEqual(quiz.questions[0].explanation, "Explication 1")

    def test_json_wrapped_in_text_and_code_fences_is_accepted(self):
        wrapped = "Voici le QCM :\n```json\n" + quiz_json(3) + "\n```\nBonne chance !"
        self.assertEqual(len(parse_quiz(wrapped).questions), 3)

    def test_key_aliases_and_letter_answers_are_accepted(self):
        items = [{"q": f"Q{i}", "options": ["x", "y", "z", "w"], "reponse": "C"} for i in range(3)]
        quiz = parse_quiz(raw(*items))
        self.assertTrue(all(q.answer == 2 for q in quiz.questions))

    def test_invalid_documents_are_rejected(self):
        bad_inputs = {
            "vide": "",
            "texte seul": "Désolé, je ne peux pas.",
            "json cassé": '{"questions": [}',
            "tableau": "[1, 2, 3]",
            "sans clé questions": '{"titre": "x"}',
            "questions non liste": '{"questions": "oui"}',
        }
        for name, text in bad_inputs.items():
            with self.subTest(name):
                with self.assertRaises(QuizFormatError):
                    parse_quiz(text)

    def test_invalid_questions_are_dropped_and_minimum_is_enforced(self):
        good = [valid_question(i) for i in range(3)]
        broken = [
            valid_question(9, bonne_reponse=7),                 # indice hors limites
            valid_question(9, options=["a", "a", "b", "c"]),    # options en double
            valid_question(9, options=["a", "", "b", "c"]),     # option vide
            valid_question(9, question="  "),                   # énoncé vide
            valid_question(9, bonne_reponse=True),              # booléen refusé
            "pas une question",
        ]
        self.assertEqual(len(parse_quiz(raw(*good, *broken)).questions), 3)
        with self.assertRaises(QuizFormatError):
            parse_quiz(raw(*good[:2], *broken))  # seulement 2 valides < 3 minimum

    def test_missing_title_gets_a_default(self):
        self.assertEqual(parse_quiz(json.dumps({"questions": [valid_question(i) for i in range(3)]})).title, "QCM")


class ShuffleTests(unittest.TestCase):
    def test_shuffle_keeps_the_correct_answer_text(self):
        quiz = parse_quiz(quiz_json(5))
        for seed in range(50):
            shuffled = shuffle_options(quiz, random.Random(seed))
            for before, after in zip(quiz.questions, shuffled.questions):
                self.assertEqual(before.options[before.answer], after.options[after.answer])
                self.assertEqual(sorted(before.options), sorted(after.options))

    def test_shuffle_is_deterministic_with_a_seed_and_really_moves_answers(self):
        quiz = parse_quiz(quiz_json(5))
        self.assertEqual(shuffle_options(quiz, random.Random(3)), shuffle_options(quiz, random.Random(3)))
        positions = {shuffle_options(quiz, random.Random(s)).questions[0].answer for s in range(30)}
        self.assertGreater(len(positions), 1)


class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.quiz = parse_quiz(raw(*[valid_question(i) for i in range(4)]))  # bonne réponse = indice 1 (B)

    def test_perfect_score(self):
        result = score_quiz(self.quiz, {0: 1, 1: 1, 2: 1, 3: 1})
        self.assertEqual((result.score, result.total, result.wrong, result.percent), (4, 4, (), 100.0))

    def test_partial_score_lists_every_mistake(self):
        result = score_quiz(self.quiz, {0: 1, 1: 0, 2: None, 3: 3})
        self.assertEqual((result.score, result.total), (1, 4))
        self.assertEqual([w.number for w in result.wrong], [2, 3, 4])
        self.assertEqual(result.wrong[0].chosen, "A. a1")
        self.assertIsNone(result.wrong[1].chosen)           # question sans réponse
        self.assertEqual(result.wrong[0].correct, "B. b1")
        self.assertEqual(result.percent, 25.0)

    def test_invalid_answers_never_count_as_correct(self):
        result = score_quiz(self.quiz, {0: True, 1: 9, 2: "1", 3: -1})
        self.assertEqual(result.score, 0)

    def test_session_submit_stores_answers_and_result(self):
        session = QuizSession(self.quiz)
        self.assertFalse(session.submitted)
        result = session.submit({0: 1, 1: 1})
        self.assertTrue(session.submitted)
        self.assertEqual((result.score, session.answers[3]), (2, None))


class QuizTextTests(unittest.TestCase):
    def test_explanation_request_lists_each_mistake(self):
        quiz = parse_quiz(raw(*[valid_question(i) for i in range(3)], title="Pointeurs"))
        text = explanation_request("Pointeurs", score_quiz(quiz, {0: 1, 1: 0}))
        for expected in ("Pointeurs", "1/3", "Question 2", "Question 3", "pas de réponse", "bonne réponse : B. b1"):
            self.assertIn(expected, text)
        self.assertNotIn("Question 1 :", text)

    def test_context_summary_contains_the_correct_answers(self):
        summary = context_summary(parse_quiz(quiz_json(3, "Tris")))
        self.assertIn("Tris", summary)
        self.assertIn("bonne réponse : A. Option A0", summary)


if __name__ == "__main__":
    unittest.main()
