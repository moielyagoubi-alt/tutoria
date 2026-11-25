"""Tests de l'interface avec le framework officiel de Streamlit (streamlit.testing.v1.AppTest).

Ils exécutent réellement app.py, avec un faux client Claude (aucun appel réseau, aucune vraie clé).
Ils sont ignorés automatiquement si Streamlit n'est pas installé.
"""
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.support import FAKE_KEY, FakeClient, FakeStream, anthropic
from config import MODES

try:
    from streamlit.testing.v1 import AppTest
    HAVE_STREAMLIT = True
except Exception:  # Streamlit absent ou trop ancien
    HAVE_STREAMLIT = False

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


def new_app(key=FAKE_KEY):
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.secrets["ANTHROPIC_API_KEY"] = key
    return at


def all_text(at):
    return " ".join(str(el.value) for el in at.markdown)


@unittest.skipUnless(HAVE_STREAMLIT, "Streamlit n'est pas installé : pip install -r requirements.txt")
class AppTests(unittest.TestCase):
    def setUp(self):
        # Neutralise une éventuelle clé présente dans l'environnement ou un fichier .env local.
        patcher = patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_app_loads_and_shows_the_five_modes(self):
        at = new_app().run()
        self.assertEqual(len(at.exception), 0, [e.value for e in at.exception])
        self.assertEqual(at.title[0].value, "🎓 TutorIA")
        options = at.radio(key="mode").options
        for info in MODES.values():
            self.assertIn(info.label, options)

    def test_missing_key_shows_a_french_message_instead_of_crashing(self):
        at = new_app(key="").run()
        self.assertEqual(len(at.exception), 0, [e.value for e in at.exception])
        self.assertTrue(any("Clé API" in str(e.value) for e in at.error))
        self.assertEqual(len(at.chat_input), 0)  # pas de zone de saisie sans clé

    def test_a_message_gets_a_streamed_answer(self):
        client = FakeClient(streams=[FakeStream(["Réponse ", "simulée."])])
        with patch.object(anthropic, "Anthropic", return_value=client):
            at = new_app().run()
            at.chat_input[0].set_value("Bonjour").run()
        self.assertEqual(len(at.exception), 0, [e.value for e in at.exception])
        self.assertIn("Réponse simulée.", all_text(at))

    def test_context_is_sent_on_the_second_message(self):
        client = FakeClient(streams=[FakeStream(["Premier."]), FakeStream(["Second."])])
        with patch.object(anthropic, "Anthropic", return_value=client):
            at = new_app().run()
            at.chat_input[0].set_value("Question 1").run()
            at.chat_input[0].set_value("Question 2").run()
        self.assertEqual([m["role"] for m in client.messages.stream_calls[1]["messages"]], ["user", "assistant", "user"])

    def test_demo_scenario_sends_two_real_messages_with_context(self):
        client = FakeClient(streams=[FakeStream(["Quicksort…"]), FakeStream(["Pire cas…"])])
        with patch.object(anthropic, "Anthropic", return_value=client):
            at = new_app().run()
            at.button(key="scenario_1").click().run()
        self.assertEqual(len(at.exception), 0, [e.value for e in at.exception])
        self.assertEqual(len(at.session_state["conversation"].messages), 4)
        self.assertEqual(len(client.messages.stream_calls[1]["messages"]), 3)


if __name__ == "__main__":
    unittest.main()
