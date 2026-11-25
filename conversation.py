"""Gestion de l'historique de conversation (contexte envoyé à l'IA).

L'API Claude n'a pas de mémoire : à chaque appel, on lui renvoie l'historique utile.
Ce module garantit qu'il est borné, qu'il commence par un message de l'étudiant et que
les rôles alternent correctement. Aucune dépendance à Streamlit ni à l'API.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Optional

from config import MODE_DISCUTER, MODE_QCM
from quiz import Quiz, QuizSession, context_summary


@dataclass
class Message:
    role: str                  # "user" ou "assistant"
    content: str               # texte réellement envoyé à l'API (consigne du mode incluse)
    display: str = ""          # texte affiché dans l'interface
    mode: str = MODE_DISCUTER
    quiz_id: Optional[str] = None
    interrupted: bool = False  # réponse coupée par une erreur
    truncated: bool = False    # réponse coupée par la limite de longueur


@dataclass
class ErrorInfo:
    """Dernière erreur à afficher, avec éventuellement la demande à rejouer (mode, texte)."""

    message: str
    code: str = "error"
    retry: Optional[tuple[str, str]] = None


class Conversation:
    def __init__(self, history_limit: int = 20, max_history_chars: int = 60_000) -> None:
        self.history_limit = max(1, history_limit)
        self.max_history_chars = max(1_000, max_history_chars)
        self.messages: list[Message] = []
        self.quizzes: dict[str, QuizSession] = {}
        self.last_error: Optional[ErrorInfo] = None

    # -- ajout / suppression ------------------------------------------------ #
    def add_user(self, display: str, content: str, mode: str = MODE_DISCUTER) -> Message:
        message = Message("user", content, display, mode)
        self.messages.append(message)
        return message

    def add_assistant(self, text: str, *, interrupted: bool = False, truncated: bool = False) -> Message:
        message = Message("assistant", text, text, interrupted=interrupted, truncated=truncated)
        self.messages.append(message)
        return message

    def add_quiz(self, quiz: Quiz) -> str:
        """Enregistre un QCM : affiché comme un quiz, mémorisé sous forme de résumé textuel."""
        quiz_id = uuid.uuid4().hex[:8]
        self.quizzes[quiz_id] = QuizSession(quiz)
        self.messages.append(Message("assistant", context_summary(quiz), "", MODE_QCM, quiz_id))
        return quiz_id

    def discard(self, message: Message) -> None:
        """Retire un message s'il est le dernier de la conversation (échec de la requête)."""
        if self.messages and self.messages[-1] is message:
            self.messages.pop()

    def drop_incomplete(self) -> bool:
        """Retire une demande restée sans réponse (exécution interrompue) et propose de la rejouer."""
        if self.messages and self.messages[-1].role == "user":
            orphan = self.messages.pop()
            self.last_error = ErrorInfo(
                "La dernière demande a été interrompue avant la fin de la réponse. Vous pouvez la relancer.",
                "interrupted",
                retry=(orphan.mode, orphan.display),
            )
            return True
        return False

    def clear_error(self) -> None:
        self.last_error = None

    def reset(self) -> None:
        self.messages.clear()
        self.quizzes.clear()
        self.last_error = None

    # -- contexte envoyé à l'API ------------------------------------------- #
    def api_messages(self) -> list[dict[str, str]]:
        """Historique borné, au format de l'API : commence par l'étudiant, rôles alternés."""
        raw = [{"role": m.role, "content": m.content} for m in self.messages if m.content.strip()]
        raw = raw[-self.history_limit :]

        merged: list[dict[str, str]] = []
        for item in raw:  # fusionne deux messages consécutifs de même rôle
            if merged and merged[-1]["role"] == item["role"]:
                merged[-1] = {"role": item["role"], "content": merged[-1]["content"] + "\n\n" + item["content"]}
            else:
                merged.append(dict(item))

        def drop_leading_assistant() -> None:
            while merged and merged[0]["role"] != "user":
                merged.pop(0)

        drop_leading_assistant()
        while len(merged) > 1 and sum(len(m["content"]) for m in merged) > self.max_history_chars:
            merged.pop(0)  # on oublie d'abord les échanges les plus anciens
            drop_leading_assistant()
        return merged
