"""Logique pédagogique des QCM : validation du JSON, mélange, score et explication des erreurs.

Ce module ne dépend ni de Streamlit ni de l'API : il est entièrement testable.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from typing import Mapping, Optional

LETTERS = "ABCDEFGH"


class QuizFormatError(ValueError):
    """Le texte renvoyé par l'IA n'est pas un QCM exploitable."""


@dataclass(frozen=True)
class Question:
    text: str
    options: tuple[str, ...]
    answer: int  # indice (0-based) de la bonne option
    explanation: str = ""


@dataclass(frozen=True)
class Quiz:
    title: str
    questions: tuple[Question, ...]


@dataclass(frozen=True)
class WrongAnswer:
    number: int            # numéro de la question (à partir de 1)
    question: str
    chosen: Optional[str]  # None = question sans réponse
    correct: str
    explanation: str


@dataclass(frozen=True)
class QuizResult:
    score: int
    total: int
    wrong: tuple[WrongAnswer, ...]

    @property
    def percent(self) -> float:
        return 100.0 * self.score / self.total if self.total else 0.0


# --------------------------------------------------------------------------- #
# Lecture et validation du JSON produit par l'IA
# --------------------------------------------------------------------------- #
def _extract_json(raw: str) -> dict:
    """Isole l'objet JSON même si l'IA a ajouté du texte ou des balises ``` autour."""
    if not isinstance(raw, str) or not raw.strip():
        raise QuizFormatError("Réponse vide.")
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        raise QuizFormatError("Aucun objet JSON trouvé.")
    try:
        data = json.loads(raw[start : end + 1])
    except json.JSONDecodeError as exc:
        raise QuizFormatError(f"JSON invalide : {exc.msg}") from exc
    if not isinstance(data, dict):
        raise QuizFormatError("Le JSON n'est pas un objet.")
    return data


def _to_index(value: object, n_options: int) -> Optional[int]:
    """Convertit une « bonne réponse » (entier, '2' ou lettre 'C') en indice valide, sinon None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        index = value
    elif isinstance(value, str):
        text = value.strip()
        if text.isdigit():
            index = int(text)
        elif len(text) == 1 and text.upper() in LETTERS:
            index = LETTERS.index(text.upper())
        else:
            return None
    else:
        return None
    return index if 0 <= index < n_options else None


def _parse_question(item: object) -> Optional[Question]:
    """Valide une question ; retourne None si elle est inutilisable."""
    if not isinstance(item, dict):
        return None
    text = item.get("question", item.get("q"))
    options = item.get("options")
    if not isinstance(text, str) or not text.strip() or not isinstance(options, list):
        return None
    cleaned = [("" if o is None else str(o).strip()) for o in options]
    # Une option vide fausserait l'indice de la bonne réponse : on rejette la question.
    if len(cleaned) < 2 or any(not o for o in cleaned):
        return None
    if len({o.lower() for o in cleaned}) != len(cleaned):  # options en double
        return None
    answer = _to_index(item.get("bonne_reponse", item.get("reponse", item.get("answer"))), len(cleaned))
    if answer is None:
        return None
    explanation = item.get("explication", item.get("explanation", ""))
    return Question(text.strip(), tuple(cleaned), answer, str(explanation).strip() if explanation else "")


def parse_quiz(raw: str, *, min_questions: int = 3) -> Quiz:
    """Transforme la réponse de l'IA en Quiz validé, ou lève QuizFormatError."""
    data = _extract_json(raw)
    items = data.get("questions")
    if not isinstance(items, list):
        raise QuizFormatError("La clé « questions » est absente ou invalide.")
    questions = [q for q in (_parse_question(i) for i in items) if q is not None]
    if len(questions) < min_questions:
        raise QuizFormatError(f"{len(questions)} question(s) valide(s) sur {len(items)} ; {min_questions} minimum.")
    title = str(data.get("titre") or data.get("title") or "").strip() or "QCM"
    return Quiz(title, tuple(questions))


def shuffle_options(quiz: Quiz, rng: Optional[random.Random] = None) -> Quiz:
    """Mélange les options de chaque question (les IA placent souvent la bonne réponse en B ou C)."""
    rng = rng or random.Random()
    shuffled = []
    for q in quiz.questions:
        order = list(range(len(q.options)))
        rng.shuffle(order)
        shuffled.append(
            Question(q.text, tuple(q.options[i] for i in order), order.index(q.answer), q.explanation)
        )
    return Quiz(quiz.title, tuple(shuffled))


# --------------------------------------------------------------------------- #
# Score, explication des erreurs, mémoire du contexte
# --------------------------------------------------------------------------- #
def _label(question: Question, index: int) -> str:
    return f"{LETTERS[index]}. {question.options[index]}"


def score_quiz(quiz: Quiz, answers: Mapping[int, Optional[int]]) -> QuizResult:
    """Calcule le score. Une question sans réponse (ou invalide) compte comme fausse."""
    score, wrong = 0, []
    for i, q in enumerate(quiz.questions):
        chosen = answers.get(i)
        if chosen == q.answer and not isinstance(chosen, bool):
            score += 1
            continue
        valid = isinstance(chosen, int) and not isinstance(chosen, bool) and 0 <= chosen < len(q.options)
        wrong.append(
            WrongAnswer(i + 1, q.text, _label(q, chosen) if valid else None, _label(q, q.answer), q.explanation)
        )
    return QuizResult(score, len(quiz.questions), tuple(wrong))


@dataclass
class QuizSession:
    """État d'un QCM affiché à l'étudiant : réponses données et validation."""

    quiz: Quiz
    answers: dict = field(default_factory=dict)
    submitted: bool = False

    def submit(self, answers: Mapping[int, Optional[int]]) -> QuizResult:
        self.answers = {i: answers.get(i) for i in range(len(self.quiz.questions))}
        self.submitted = True
        return self.result()

    def result(self) -> QuizResult:
        return score_quiz(self.quiz, self.answers)


def explanation_request(title: str, result: QuizResult) -> str:
    """Message envoyé à l'IA pour qu'elle explique les erreurs du QCM."""
    lines = [f"J’ai passé le QCM « {title} » et j’ai obtenu {result.score}/{result.total}. Voici mes erreurs :"]
    for w in result.wrong:
        mine = w.chosen or "pas de réponse"
        lines.append(f"- Question {w.number} : « {w.question} » — ma réponse : {mine} ; bonne réponse : {w.correct}.")
    lines.append(
        "Explique-moi chacune de ces erreurs : pourquoi ma réponse est fausse, pourquoi la bonne réponse est "
        "correcte et comment éviter ce piège."
    )
    return "\n".join(lines)


def context_summary(quiz: Quiz) -> str:
    """Résumé textuel du QCM, mémorisé dans l'historique pour que l'IA s'en souvienne ensuite."""
    items = " | ".join(
        f"{i}. {q.text} (bonne réponse : {_label(q, q.answer)})" for i, q in enumerate(quiz.questions, 1)
    )
    return f"[QCM « {quiz.title} » présenté à l’étudiant] {items}"
