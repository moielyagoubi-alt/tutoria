"""Outils communs aux tests : SDK (réel ou faux), faux client en streaming, exceptions, données."""
from __future__ import annotations

import json
import sys
from dataclasses import replace
from types import SimpleNamespace

try:
    import anthropic  # vrai SDK installé : on l'utilise tel quel
    USING_FAKE_SDK = False
except ImportError:
    from tests import fake_anthropic as anthropic  # type: ignore[no-redef]
    sys.modules["anthropic"] = anthropic
    USING_FAKE_SDK = True

from config import Settings  # noqa: E402
from prompts import StudyContext  # noqa: E402

# Fausse clé construite à l'exécution : le dépôt ne contient aucune chaîne ressemblant à une vraie clé.
FAKE_KEY = "sk-" + "ant-" + "test-0123456789abcdefghij"
CTX = StudyContext("Informatique", "Licence 2")


def make_settings(**overrides) -> Settings:
    base = Settings(api_key=FAKE_KEY, model="modele-de-test", max_tokens=321, quiz_max_tokens=654)
    return replace(base, **overrides)


def make_exc(cls, message: str = "erreur de test", status: int | None = None) -> Exception:
    """Fabrique une exception du SDK sans passer par son constructeur (indépendant des versions)."""
    exc = cls.__new__(cls)
    Exception.__init__(exc, message)
    exc.message = message
    exc.body = None
    if status is not None:
        exc.status_code = status
    return exc


class FakeStream:
    """Imite `client.messages.stream(...)` : gestionnaire de contexte avec `text_stream`."""

    def __init__(self, chunks, stop_reason="end_turn", fail_after=None, error=None):
        self.chunks, self.stop_reason = list(chunks), stop_reason
        self.fail_after, self.error = fail_after, error

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    @property
    def text_stream(self):
        for index, chunk in enumerate(self.chunks):
            if self.fail_after is not None and index == self.fail_after:
                raise self.error
            yield chunk
        if self.fail_after is not None and self.fail_after >= len(self.chunks):
            raise self.error

    def get_final_message(self):
        return SimpleNamespace(stop_reason=self.stop_reason)


class FakeMessages:
    def __init__(self, streams=(), creates=()):
        self._streams, self._creates = list(streams), list(creates)
        self.stream_calls: list[dict] = []
        self.create_calls: list[dict] = []

    def stream(self, **kwargs):
        self.stream_calls.append(kwargs)
        item = self._streams.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    def create(self, **kwargs):
        self.create_calls.append(kwargs)
        item = self._creates.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item


class FakeClient:
    def __init__(self, streams=(), creates=()):
        self.messages = FakeMessages(streams, creates)


def text_message(text: str, stop_reason: str = "end_turn"):
    return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], stop_reason=stop_reason)


def quiz_json(n: int = 5, title: str = "QCM de test") -> str:
    questions = [
        {
            "question": f"Question {i + 1} ?",
            "options": [f"Option A{i}", f"Option B{i}", f"Option C{i}", f"Option D{i}"],
            "bonne_reponse": i % 4,
            "explication": f"Explication {i + 1}",
        }
        for i in range(n)
    ]
    return json.dumps({"titre": title, "questions": questions}, ensure_ascii=False)
