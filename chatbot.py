"""Connexion à l'API Claude (SDK officiel Anthropic) et orchestration d'un tour de conversation.

Ce module est la SEULE partie de l'application qui parle à l'API. Il ne dépend pas de Streamlit.
Responsabilités :
  * créer le client avec la clé lue côté serveur (jamais envoyée au navigateur) ;
  * envoyer l'historique + les instructions système, en streaming (réponses affichées au fil de l'eau) ;
  * générer un QCM en JSON, le valider et retenter une fois s'il est mal formé ;
  * traduire toute erreur technique en message clair en français, sans jamais exposer la clé.
"""
from __future__ import annotations

import logging
import random
import traceback
from dataclasses import dataclass
from typing import Callable, Optional, Sequence

import anthropic

from config import MODE_QCM, MODES, Settings
from conversation import Conversation, ErrorInfo
from prompts import StudyContext, build_system_prompt, build_user_prompt, quiz_retry_reminder
from quiz import QuizFormatError, parse_quiz, shuffle_options
from security import redact

logger = logging.getLogger("tutoria")


class ChatbotError(Exception):
    """Erreur dont le message est déjà prêt à être affiché à l'étudiant."""

    def __init__(self, user_message: str, code: str = "error", retryable: bool = True) -> None:
        super().__init__(user_message)
        self.user_message = user_message
        self.code = code
        self.retryable = retryable


def translate_error(exc: BaseException, secrets: Sequence[Optional[str]] = ()) -> ChatbotError:
    """Convertit une exception (SDK, réseau, ...) en ChatbotError claire, en français.

    Le texte brut de l'exception n'est jamais montré à l'étudiant ; il est seulement journalisé,
    après masquage de la clé API.
    """
    if isinstance(exc, ChatbotError):
        return exc

    status = getattr(exc, "status_code", None)
    detail = redact(str(exc), *secrets)
    logger.warning("Erreur lors de l'appel à l'API : %s (statut=%s) %s", type(exc).__name__, status, detail)
    lowered = detail.lower()

    if isinstance(exc, anthropic.AuthenticationError):
        return ChatbotError(
            "🔑 La clé API est invalide ou révoquée. Vérifiez la valeur de ANTHROPIC_API_KEY "
            "dans les secrets de l’application.", "invalid_key", retryable=False)
    if isinstance(exc, anthropic.PermissionDeniedError):
        return ChatbotError(
            "🚫 Accès refusé par l’API : cette clé n’est pas autorisée à utiliser ce modèle ou cette "
            "fonctionnalité.", "forbidden", retryable=False)
    if isinstance(exc, anthropic.NotFoundError):
        return ChatbotError(
            "Modèle introuvable. Vérifiez la valeur de ANTHROPIC_MODEL (identifiant à jour dans la "
            "documentation officielle d’Anthropic).", "model_not_found", retryable=False)
    if isinstance(exc, anthropic.RateLimitError):
        return ChatbotError(
            "⏳ Limite de requêtes atteinte. Patientez quelques instants avant de réessayer.", "rate_limited")
    if isinstance(exc, anthropic.BadRequestError):
        if "credit balance" in lowered:
            return ChatbotError(
                "💳 Le crédit du compte API est insuffisant. Ajoutez des crédits dans la Console Anthropic "
                "(la facturation de l’API est distincte de l’abonnement Claude).", "billing", retryable=False)
        if "too long" in lowered or "too many tokens" in lowered:
            return ChatbotError(
                "Le texte envoyé ou la conversation est trop long. Raccourcissez votre message ou "
                "démarrez une nouvelle conversation.", "too_long", retryable=False)
        return ChatbotError(
            "La requête a été refusée par l’API. Reformulez votre message ou démarrez une nouvelle "
            "conversation.", "bad_request", retryable=False)
    if isinstance(exc, anthropic.APIStatusError):
        if status == 413:
            return ChatbotError(
                "Le texte envoyé est trop long. Raccourcissez votre message.", "too_long", retryable=False)
        if isinstance(status, int) and status >= 500:  # inclut 529 (service surchargé)
            return ChatbotError(
                "Le service d’IA est momentanément surchargé ou indisponible. Réessayez dans quelques "
                "instants.", "overloaded")
        return ChatbotError(
            f"Erreur de l’API (code {status}). Réessayez ; si le problème persiste, prévenez "
            "l’administrateur.", "api_error")
    if isinstance(exc, anthropic.APITimeoutError):  # à tester AVANT APIConnectionError (sous-classe)
        return ChatbotError("⌛ L’IA met trop de temps à répondre. Réessayez dans un instant.", "timeout")
    if isinstance(exc, anthropic.APIConnectionError):
        return ChatbotError(
            "📡 Impossible de joindre l’API (problème de connexion). Vérifiez le réseau puis réessayez.",
            "connection")

    logger.error("Erreur inattendue :\n%s",
                 redact("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)), *secrets))
    return ChatbotError(
        "Une erreur inattendue est survenue. Réessayez ; si le problème persiste, prévenez "
        "l’administrateur.", "unexpected")


@dataclass
class TurnResult:
    """Résultat d'un tour de conversation. Les erreurs ne sont pas levées : elles sont décrites ici."""

    ok: bool
    error: Optional[ChatbotError] = None
    truncated: bool = False
    quiz_id: Optional[str] = None


class TutorBot:
    """Orchestre un tour : prompt du mode -> appel Claude -> mise à jour de la conversation."""

    def __init__(self, settings: Settings, client=None, rng: Optional[random.Random] = None) -> None:
        self.settings = settings
        self._secrets = (settings.api_key, settings.access_code)
        self._rng = rng or random.Random()
        if client is not None:  # client injecté (tests)
            self._client = client
        elif not settings.api_key:
            raise ChatbotError(
                "🔑 Aucune clé API Anthropic n’est configurée. Renseignez ANTHROPIC_API_KEY dans les "
                "secrets Streamlit ou dans le fichier .env.", "missing_key", retryable=False)
        else:
            self._client = anthropic.Anthropic(
                api_key=settings.api_key,
                max_retries=settings.max_retries,
                timeout=settings.timeout_seconds,
            )

    # ------------------------------------------------------------------ #
    def respond(
        self,
        conversation: Conversation,
        mode: str,
        text: str,
        ctx: StudyContext,
        on_delta: Optional[Callable[[str], None]] = None,
    ) -> TurnResult:
        """Traite un message d'étudiant. `on_delta` reçoit le texte cumulé à chaque morceau reçu."""
        text = (text or "").strip()
        if mode not in MODES:
            return TurnResult(False, ChatbotError("Mode pédagogique inconnu.", "bad_mode", retryable=False))
        if not text:
            return TurnResult(False, ChatbotError("Écrivez d’abord un message.", "empty_input", retryable=False))

        prompt = build_user_prompt(mode, text, ctx, n_questions=self.settings.quiz_questions)
        user_message = conversation.add_user(text, prompt, mode)
        conversation.clear_error()
        system = build_system_prompt(ctx)
        try:
            if mode == MODE_QCM:
                return self._respond_quiz(conversation, system)
            return self._respond_text(conversation, system, on_delta)
        except Exception as exc:  # noqa: BLE001 - toute erreur devient un message clair
            error = translate_error(exc, self._secrets)
            conversation.discard(user_message)  # la demande n'a pas abouti : elle ne pollue pas le contexte
            conversation.last_error = ErrorInfo(
                error.user_message, error.code, retry=(mode, text) if error.retryable else None)
            return TurnResult(False, error)

    # ------------------------------------------------------------------ #
    def _respond_text(
        self, conversation: Conversation, system: str, on_delta: Optional[Callable[[str], None]]
    ) -> TurnResult:
        parts: list[str] = []
        stop_reason = None
        try:
            with self._client.messages.stream(
                model=self.settings.model,
                max_tokens=self.settings.max_tokens,
                system=system,
                messages=conversation.api_messages(),
            ) as stream:
                for delta in stream.text_stream:
                    parts.append(delta)
                    if on_delta:
                        on_delta("".join(parts))
                stop_reason = getattr(stream.get_final_message(), "stop_reason", None)
        except Exception as exc:  # noqa: BLE001
            partial = "".join(parts)
            if not partial.strip():
                raise  # rien à sauver : géré par respond()
            error = translate_error(exc, self._secrets)  # réponse interrompue : on conserve le début
            conversation.add_assistant(partial, interrupted=True)
            conversation.last_error = ErrorInfo(
                error.user_message + " La réponse ci-dessus est incomplète : écrivez « continue » pour la poursuivre.",
                error.code,
            )
            return TurnResult(False, error)

        answer = "".join(parts)
        if stop_reason == "refusal":
            raise ChatbotError("🚫 L’IA a refusé de traiter cette demande. Reformulez-la autrement.", "refused",
                               retryable=False)
        if not answer.strip():
            raise ChatbotError("L’IA n’a renvoyé aucune réponse. Reformulez ou précisez votre demande.",
                               "empty_response")
        truncated = stop_reason == "max_tokens"
        conversation.add_assistant(answer, truncated=truncated)
        return TurnResult(True, truncated=truncated)

    def _respond_quiz(self, conversation: Conversation, system: str) -> TurnResult:
        messages = conversation.api_messages()
        for attempt in range(2):  # une seule nouvelle tentative si le JSON est mal formé
            sent = messages
            if attempt == 1:
                sent = messages[:-1] + [
                    {"role": "user", "content": messages[-1]["content"] + "\n\n" + quiz_retry_reminder()}
                ]
            response = self._client.messages.create(
                model=self.settings.model,
                max_tokens=self.settings.quiz_max_tokens,
                system=system,
                messages=sent,
            )
            if getattr(response, "stop_reason", None) == "refusal":
                raise ChatbotError("🚫 L’IA a refusé de traiter cette demande. Reformulez-la autrement.",
                                   "refused", retryable=False)
            raw = "".join(b.text for b in response.content if getattr(b, "type", None) == "text")
            if not raw.strip():
                raise ChatbotError("L’IA n’a renvoyé aucune réponse. Reformulez ou précisez votre demande.",
                                   "empty_response")
            try:
                quiz = parse_quiz(raw)
            except QuizFormatError as exc:
                logger.warning("QCM invalide (tentative %d/2) : %s", attempt + 1, exc)
                continue
            quiz_id = conversation.add_quiz(shuffle_options(quiz, self._rng))
            return TurnResult(True, quiz_id=quiz_id)
        raise ChatbotError(
            "Le QCM généré n’était pas exploitable (format invalide). Réessayez, éventuellement avec un "
            "thème plus précis.", "invalid_quiz")


def build_bot(settings: Settings) -> TutorBot:
    """Fabrique le TutorBot de l'application (point d'entrée unique, facile à remplacer dans les tests)."""
    return TutorBot(settings)
