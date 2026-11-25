import unittest

from tests import support  # noqa: F401
from tests.support import quiz_json
from conversation import Conversation
from quiz import parse_quiz


def exchange(conv, n):
    conv.add_user(f"Q{n}", f"Q{n}")
    conv.add_assistant(f"R{n}")


class ConversationTests(unittest.TestCase):
    def test_messages_alternate_and_start_with_the_student(self):
        conv = Conversation()
        exchange(conv, 1)
        conv.add_user("Q2", "Q2")
        msgs = conv.api_messages()
        self.assertEqual([m["role"] for m in msgs], ["user", "assistant", "user"])
        self.assertEqual(msgs[0], {"role": "user", "content": "Q1"})

    def test_history_is_bounded_and_never_starts_with_the_assistant(self):
        conv = Conversation(history_limit=4)
        for n in (1, 2, 3):
            exchange(conv, n)
        conv.add_user("Q4", "Q4")  # 7 messages ; les 4 derniers = R2, Q3, R3, Q4
        msgs = conv.api_messages()
        self.assertEqual(msgs[0]["role"], "user")
        self.assertEqual([m["content"] for m in msgs], ["Q3", "R3", "Q4"])

    def test_consecutive_messages_of_the_same_role_are_merged(self):
        conv = Conversation()
        conv.add_user("a", "a")
        conv.add_user("b", "b")
        msgs = conv.api_messages()
        self.assertEqual(msgs, [{"role": "user", "content": "a\n\nb"}])

    def test_character_budget_forgets_oldest_exchanges_first(self):
        conv = Conversation(max_history_chars=1_000)
        conv.add_user("x" * 600, "x" * 600)
        conv.add_assistant("y" * 600)
        conv.add_user("derniere", "derniere")
        msgs = conv.api_messages()
        self.assertEqual([m["content"] for m in msgs], ["derniere"])

    def test_empty_messages_are_skipped(self):
        conv = Conversation()
        conv.add_user("a", "a")
        conv.add_assistant("   ")
        self.assertEqual(len(conv.api_messages()), 1)

    def test_orphan_request_is_dropped_and_can_be_retried(self):
        conv = Conversation()
        exchange(conv, 1)
        conv.add_user("Q2", "prompt Q2", mode="resumer")
        self.assertTrue(conv.drop_incomplete())
        self.assertEqual(len(conv.messages), 2)
        self.assertEqual(conv.last_error.retry, ("resumer", "Q2"))
        self.assertFalse(conv.drop_incomplete())  # plus rien à retirer

    def test_discard_only_removes_the_last_message(self):
        conv = Conversation()
        first = conv.add_user("a", "a")
        conv.add_assistant("r")
        conv.discard(first)
        self.assertEqual(len(conv.messages), 2)

    def test_quiz_is_stored_for_display_and_remembered_in_context(self):
        conv = Conversation()
        conv.add_user("les tris", "prompt qcm", mode="qcm")
        quiz_id = conv.add_quiz(parse_quiz(quiz_json(3, "Tris")))
        last = conv.messages[-1]
        self.assertEqual((last.quiz_id, last.display, last.role), (quiz_id, "", "assistant"))
        self.assertIn("bonne réponse", conv.api_messages()[-1]["content"])
        self.assertIn(quiz_id, conv.quizzes)

    def test_reset_clears_everything(self):
        conv = Conversation()
        conv.add_quiz(parse_quiz(quiz_json(3)))
        conv.last_error = object()
        conv.reset()
        self.assertEqual((conv.messages, conv.quizzes, conv.last_error), ([], {}, None))


if __name__ == "__main__":
    unittest.main()
