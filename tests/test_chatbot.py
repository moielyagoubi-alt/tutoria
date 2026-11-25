import logging
import random
import unittest

from tests.support import (CTX, FAKE_KEY, FakeClient, FakeStream, anthropic, make_exc, make_settings, quiz_json,
                           text_message)
from chatbot import ChatbotError, TutorBot, build_bot, translate_error
from config import MODE_CORRIGER, MODE_DISCUTER, MODE_EXERCICES, MODE_QCM, MODE_RESUMER
from conversation import Conversation


class BotTestCase(unittest.TestCase):
    def setUp(self):
        self.conv = Conversation()

    def bot(self, client, **settings):
        return TutorBot(make_settings(**settings), client=client, rng=random.Random(0))


class ConversationFlowTests(BotTestCase):
    def test_discuter_streams_the_answer_and_stores_it(self):
        client = FakeClient(streams=[FakeStream(["Un pointeur ", "est une adresse."])])
        seen = []
        result = self.bot(client).respond(self.conv, MODE_DISCUTER, "C’est quoi un pointeur ?", CTX, on_delta=seen.append)
        self.assertTrue(result.ok)
        self.assertEqual(seen, ["Un pointeur ", "Un pointeur est une adresse."])  # texte cumulé à chaque morceau
        self.assertEqual([m.role for m in self.conv.messages], ["user", "assistant"])
        self.assertEqual(self.conv.messages[1].display, "Un pointeur est une adresse.")
        call = client.messages.stream_calls[0]
        self.assertEqual((call["model"], call["max_tokens"]), ("modele-de-test", 321))
        self.assertIn("Informatique", call["system"])
        self.assertIn("Licence 2", call["system"])
        self.assertEqual(call["messages"], [{"role": "user", "content": "C’est quoi un pointeur ?"}])

    def test_each_text_mode_sends_its_own_instructions(self):
        for mode, marker in ((MODE_RESUMER, "[MODE RÉSUMÉ]"), (MODE_EXERCICES, "[MODE EXERCICES]"),
                             (MODE_CORRIGER, "[MODE CORRECTION]")):
            with self.subTest(mode=mode):
                conv, client = Conversation(), FakeClient(streams=[FakeStream(["ok"])])
                self.assertTrue(self.bot(client).respond(conv, mode, "contenu de test", CTX).ok)
                sent = client.messages.stream_calls[0]["messages"][-1]["content"]
                self.assertIn(marker, sent)
                self.assertIn("contenu de test", sent)
                self.assertEqual(conv.messages[0].display, "contenu de test")  # l'interface affiche la saisie brute
                self.assertEqual(conv.messages[0].mode, mode)

    def test_context_is_kept_between_turns(self):
        client = FakeClient(streams=[FakeStream(["Le tri rapide choisit un pivot."]),
                                     FakeStream(["Dans le pire cas : O(n²)."])])
        bot = self.bot(client)
        bot.respond(self.conv, MODE_DISCUTER, "Explique quicksort", CTX)
        bot.respond(self.conv, MODE_DISCUTER, "Et dans le pire cas ?", CTX)
        second = client.messages.stream_calls[1]["messages"]
        self.assertEqual([m["role"] for m in second], ["user", "assistant", "user"])
        self.assertEqual(second[0]["content"], "Explique quicksort")
        self.assertIn("pivot", second[1]["content"])
        self.assertEqual(second[2]["content"], "Et dans le pire cas ?")

    def test_history_sent_to_the_api_is_bounded(self):
        conv = Conversation(history_limit=4)
        client = FakeClient(streams=[FakeStream([f"R{n}"]) for n in (1, 2, 3)])
        bot = self.bot(client)
        for n in (1, 2, 3):
            bot.respond(conv, MODE_DISCUTER, f"Q{n}", CTX)
        third = client.messages.stream_calls[2]["messages"]
        self.assertLessEqual(len(third), 4)
        self.assertEqual(third[0]["role"], "user")
        self.assertNotIn("Q1", [m["content"] for m in third])

    def test_truncated_answer_is_flagged(self):
        client = FakeClient(streams=[FakeStream(["texte coupé"], stop_reason="max_tokens")])
        result = self.bot(client).respond(self.conv, MODE_DISCUTER, "Question", CTX)
        self.assertTrue(result.ok and result.truncated)
        self.assertTrue(self.conv.messages[-1].truncated)

    def test_empty_input_and_unknown_mode_never_reach_the_api(self):
        client = FakeClient()
        bot = self.bot(client)
        self.assertEqual(bot.respond(self.conv, MODE_DISCUTER, "   ", CTX).error.code, "empty_input")
        self.assertEqual(bot.respond(self.conv, "inconnu", "texte", CTX).error.code, "bad_mode")
        self.assertEqual((self.conv.messages, client.messages.stream_calls), ([], []))


class QuizFlowTests(BotTestCase):
    def test_qcm_is_generated_validated_and_stored(self):
        client = FakeClient(creates=[text_message(quiz_json())])
        result = self.bot(client).respond(self.conv, MODE_QCM, "les pointeurs", CTX)
        self.assertTrue(result.ok)
        self.assertEqual(len(self.conv.quizzes[result.quiz_id].quiz.questions), 5)
        call = client.messages.create_calls[0]
        self.assertEqual(call["max_tokens"], 654)
        self.assertIn("JSON", call["messages"][-1]["content"])
        self.assertEqual(self.conv.messages[-1].quiz_id, result.quiz_id)
        self.assertIn("bonne réponse", self.conv.messages[-1].content)

    def test_qcm_options_are_shuffled_without_changing_the_right_answer(self):
        client = FakeClient(creates=[text_message(quiz_json())])
        result = self.bot(client).respond(self.conv, MODE_QCM, "les pointeurs", CTX)
        for i, q in enumerate(self.conv.quizzes[result.quiz_id].quiz.questions):
            self.assertEqual(q.options[q.answer], f"Option {'ABCD'[i % 4]}{i}")

    def test_qcm_retries_once_when_the_json_is_invalid(self):
        client = FakeClient(creates=[text_message("Voici votre QCM, sans JSON."), text_message(quiz_json())])
        self.assertTrue(self.bot(client).respond(self.conv, MODE_QCM, "les arbres", CTX).ok)
        calls = client.messages.create_calls
        self.assertEqual(len(calls), 2)
        self.assertIn("RAPPEL", calls[1]["messages"][-1]["content"])
        self.assertNotIn("RAPPEL", calls[0]["messages"][-1]["content"])

    def test_qcm_fails_cleanly_after_two_invalid_answers(self):
        client = FakeClient(creates=[text_message("non"), text_message("{oops")])
        result = self.bot(client).respond(self.conv, MODE_QCM, "les arbres", CTX)
        self.assertFalse(result.ok)
        self.assertEqual(result.error.code, "invalid_quiz")
        self.assertEqual(self.conv.messages, [])
        self.assertEqual(self.conv.last_error.retry, (MODE_QCM, "les arbres"))

    def test_qcm_truncated_json_is_treated_as_invalid(self):
        truncated = quiz_json()[:-40]
        client = FakeClient(creates=[text_message(truncated, "max_tokens"), text_message(truncated, "max_tokens")])
        self.assertEqual(self.bot(client).respond(self.conv, MODE_QCM, "x", CTX).error.code, "invalid_quiz")


class ErrorHandlingTests(BotTestCase):
    def test_api_errors_become_french_messages_and_leave_no_orphan_message(self):
        cases = [
            (anthropic.AuthenticationError, 401, "invalid x-api-key", "invalid_key", False),
            (anthropic.PermissionDeniedError, 403, "forbidden", "forbidden", False),
            (anthropic.NotFoundError, 404, "model: inexistant", "model_not_found", False),
            (anthropic.RateLimitError, 429, "rate limit exceeded", "rate_limited", True),
            (anthropic.BadRequestError, 400, "Your credit balance is too low to access the API", "billing", False),
            (anthropic.BadRequestError, 400, "prompt is too long: 250000 tokens", "too_long", False),
            (anthropic.BadRequestError, 400, "champ invalide", "bad_request", False),
            (anthropic.InternalServerError, 529, "overloaded_error", "overloaded", True),
            (anthropic.APIStatusError, 418, "teapot", "api_error", True),
            (anthropic.APITimeoutError, None, "Request timed out", "timeout", True),
            (anthropic.APIConnectionError, None, "Connection error", "connection", True),
            (RuntimeError, None, "bug interne", "unexpected", True),
        ]
        for cls, status, message, code, retryable in cases:
            with self.subTest(code=code, message=message):
                conv = Conversation()
                client = FakeClient(streams=[make_exc(cls, message, status)])
                result = self.bot(client).respond(conv, MODE_DISCUTER, "Ma question", CTX)
                self.assertFalse(result.ok)
                self.assertEqual((result.error.code, result.error.retryable), (code, retryable))
                self.assertEqual(conv.messages, [])
                self.assertEqual(conv.last_error.retry, (MODE_DISCUTER, "Ma question") if retryable else None)
                self.assertNotIn(message, conv.last_error.message)  # le texte brut de l'API n'est jamais montré
                self.assertTrue(conv.last_error.message.strip())

    def test_empty_or_blank_answer_is_reported(self):
        for chunks in ([], ["  ", "\n"]):
            with self.subTest(chunks=chunks):
                conv, client = Conversation(), FakeClient(streams=[FakeStream(chunks)])
                result = self.bot(client).respond(conv, MODE_DISCUTER, "Question", CTX)
                self.assertEqual(result.error.code, "empty_response")
                self.assertEqual(conv.messages, [])
                self.assertIsNotNone(conv.last_error.retry)

    def test_empty_quiz_answer_is_reported(self):
        client = FakeClient(creates=[text_message("   ")])
        self.assertEqual(self.bot(client).respond(self.conv, MODE_QCM, "x", CTX).error.code, "empty_response")

    def test_refusal_is_reported(self):
        client = FakeClient(streams=[FakeStream(["..."], stop_reason="refusal")])
        result = self.bot(client).respond(self.conv, MODE_DISCUTER, "Question", CTX)
        self.assertEqual(result.error.code, "refused")
        self.assertEqual(self.conv.messages, [])

    def test_interrupted_stream_keeps_the_partial_answer(self):
        error = make_exc(anthropic.APIConnectionError, "connection reset")
        client = FakeClient(streams=[FakeStream(["Début de ", "réponse"], fail_after=2, error=error)])
        result = self.bot(client).respond(self.conv, MODE_DISCUTER, "Question", CTX)
        self.assertFalse(result.ok)
        self.assertEqual(result.error.code, "connection")
        last = self.conv.messages[-1]
        self.assertTrue(last.interrupted)
        self.assertEqual(last.display, "Début de réponse")
        self.assertIn("continue", self.conv.last_error.message)
        self.assertIsNone(self.conv.last_error.retry)

    def test_retry_after_a_failure_restores_a_clean_conversation(self):
        client = FakeClient(streams=[make_exc(anthropic.RateLimitError, "429", 429), FakeStream(["Voilà."])])
        bot = self.bot(client)
        self.assertFalse(bot.respond(self.conv, MODE_DISCUTER, "Question", CTX).ok)
        mode, text = self.conv.last_error.retry
        self.assertTrue(bot.respond(self.conv, mode, text, CTX).ok)
        self.assertEqual([m.role for m in self.conv.messages], ["user", "assistant"])
        self.assertIsNone(self.conv.last_error)

    def test_missing_api_key_is_reported_clearly(self):
        with self.assertRaises(ChatbotError) as caught:
            TutorBot(make_settings(api_key=None))
        self.assertEqual(caught.exception.code, "missing_key")
        with self.assertRaises(ChatbotError):
            build_bot(make_settings(api_key=None))
        self.assertIn("ANTHROPIC_API_KEY", caught.exception.user_message)

    def test_translate_error_passes_chatbot_errors_through(self):
        error = ChatbotError("déjà prêt", "x")
        self.assertIs(translate_error(error), error)


class SecretLeakTests(BotTestCase):
    def test_api_key_never_leaks_in_messages_or_warning_logs(self):
        leaking = make_exc(anthropic.APIConnectionError, f"échec avec la clé {FAKE_KEY} !")
        client = FakeClient(streams=[leaking])
        with self.assertLogs("tutoria", level=logging.WARNING) as logs:
            result = self.bot(client).respond(self.conv, MODE_DISCUTER, "Question", CTX)
        output = "\n".join(logs.output)
        self.assertNotIn(FAKE_KEY, result.error.user_message)
        self.assertNotIn(FAKE_KEY, self.conv.last_error.message)
        self.assertNotIn(FAKE_KEY, output)
        self.assertIn("[clé masquée]", output)

    def test_api_key_never_leaks_in_unexpected_error_tracebacks(self):
        client = FakeClient(streams=[make_exc(RuntimeError, f"bug avec {FAKE_KEY}")])
        with self.assertLogs("tutoria", level=logging.WARNING) as logs:
            result = self.bot(client).respond(self.conv, MODE_DISCUTER, "Question", CTX)
        self.assertEqual(result.error.code, "unexpected")
        self.assertNotIn(FAKE_KEY, "\n".join(logs.output))


if __name__ == "__main__":
    unittest.main()
