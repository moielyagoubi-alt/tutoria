"""Instructions système et gabarits de chaque mode pédagogique.

Aucun appel réseau ici : uniquement la construction de textes. C'est le « cerveau
pédagogique » de TutorIA, facile à lire, à modifier et à tester.
"""
from __future__ import annotations

from dataclasses import dataclass

from config import (
    MODE_CORRIGER,
    MODE_DISCUTER,
    MODE_EXERCICES,
    MODE_QCM,
    MODE_RESUMER,
    MODES,
)


@dataclass(frozen=True)
class StudyContext:
    """Contexte d'étude choisi par l'étudiant (discipline et niveau)."""

    discipline: str
    level: str


def clean_label(text: str, max_len: int = 60) -> str:
    """Nettoie un libellé saisi librement (une seule ligne, longueur bornée)."""
    return " ".join(str(text or "").split())[:max_len].strip()


def build_system_prompt(ctx: StudyContext) -> str:
    """Instructions système : rôle, principes pédagogiques et format de réponse."""
    return f"""Tu es TutorIA, un tuteur universitaire bienveillant, rigoureux et pédagogue.

CONTEXTE DE L’ÉTUDIANT
- Discipline : {ctx.discipline}
- Niveau : {ctx.level}

PRINCIPES PÉDAGOGIQUES
1. Réponds en français par défaut ; si l’étudiant écrit dans une autre langue, réponds dans cette langue.
2. Adapte le vocabulaire, la rigueur et les exemples à la discipline et au niveau indiqués.
3. Va du simple au complexe : idée générale, puis détail, puis exemple concret.
4. Privilégie la compréhension : justifie les étapes, signale les erreurs fréquentes, relie les notions.
5. Sois honnête : si tu n’es pas sûr, dis-le. N’invente jamais de références, d’articles de loi, de citations, de chiffres ou de sources.
6. Encourage l’étudiant et, quand c’est utile, termine par une courte question de vérification ou une piste pour aller plus loin.
7. Pour un exercice ou un devoir, guide l’étudiant (méthode, indices) plutôt que de livrer une réponse à recopier, sauf s’il demande explicitement la correction.
8. Si la demande est sans rapport avec les études, ramène poliment la conversation vers l’apprentissage.
9. Exploite le contexte des messages précédents de la conversation.

FORMAT DE RÉPONSE
- Markdown lisible : titres courts, listes, notions clés en gras, tableaux simples si utile.
- Formules mathématiques en LaTeX : $...$ en ligne et $$...$$ en bloc. N’utilise jamais le symbole $ pour un montant d’argent (écris « euros » ou « dollars »).
- Code informatique dans des blocs ``` avec le nom du langage.
- Reste concis : moins de 350 mots, sauf si la demande exige un développement plus long."""


QUIZ_JSON_FORMAT = (
    '{"titre": "...", "questions": [{"question": "...", '
    '"options": ["...", "...", "...", "..."], "bonne_reponse": 0, "explication": "..."}]}'
)


def quiz_retry_reminder() -> str:
    """Rappel ajouté lors de la seconde tentative si le premier QCM n'était pas du JSON valide."""
    return (
        "RAPPEL : ta réponse précédente n’était pas un JSON valide. Réponds uniquement par l’objet JSON "
        "demandé, sans aucun texte autour et sans balises ```, exactement au format indiqué."
    )


def build_user_prompt(mode: str, text: str, ctx: StudyContext, n_questions: int = 5) -> str:
    """Transforme la saisie de l'étudiant en consigne complète selon le mode choisi."""
    if mode not in MODES:
        raise ValueError(f"Mode pédagogique inconnu : {mode!r}")
    text = text.strip()
    where = f"(discipline : {ctx.discipline} ; niveau : {ctx.level})"

    if mode == MODE_DISCUTER:
        return text

    if mode == MODE_RESUMER:
        return (
            f"[MODE RÉSUMÉ] Résume le contenu ci-dessous pour réviser {where}.\n"
            "Structure obligatoire :\n"
            "1. **Idée centrale** (2 phrases maximum)\n"
            "2. **Notions clés** et leurs définitions\n"
            "3. **Formules, règles ou dates à retenir**\n"
            "4. **Pièges et erreurs fréquentes**\n"
            "5. **Trois questions d’auto-évaluation**\n"
            "Reste fidèle au texte fourni : n’ajoute aucune information absente du texte sans l’indiquer. "
            "S’il s’agit d’un simple sujet et non d’un texte, fais un résumé structuré de ce sujet.\n\n"
            f"CONTENU :\n{text}"
        )

    if mode == MODE_EXERCICES:
        return (
            f"[MODE EXERCICES] Génère 3 exercices sur le sujet suivant : « {text} » {where}.\n"
            "Difficulté croissante : 1 facile, 2 moyen, 3 difficile.\n"
            "Pour chaque exercice : énoncé complet et autonome, objectif pédagogique, barème indicatif.\n"
            "Ne donne PAS les corrigés. Termine en invitant l’étudiant à proposer ses réponses dans le "
            "mode « Corriger » ou à te demander un indice."
        )

    if mode == MODE_CORRIGER:
        return (
            f"[MODE CORRECTION] Corrige la production de l’étudiant ci-dessous {where} "
            "(l’énoncé est inclus s’il est fourni).\n"
            "Structure obligatoire :\n"
            "1. **Verdict global**\n"
            "2. **Note indicative** sur 20 (précise qu’elle est indicative)\n"
            "3. **Ce qui est juste**\n"
            "4. **Erreurs** : pour chaque erreur, cite le passage, explique pourquoi c’est faux et donne la bonne version\n"
            "5. **Version corrigée** (ou corrigé-type)\n"
            "6. **Conseil pour progresser**\n"
            "Sois exigeant mais encourageant. Si l’énoncé manque pour juger, dis-le et indique ce qu’il faudrait.\n\n"
            f"PRODUCTION DE L’ÉTUDIANT :\n{text}"
        )

    # MODE_QCM
    return (
        f"[MODE QCM] Crée un QCM de {n_questions} questions sur : « {text} » {where}.\n"
        "Règles : une seule bonne réponse par question ; 4 options plausibles et toutes différentes ; "
        "aucune option du type « toutes les réponses » ou « aucune des réponses » ; "
        "aucune référence aux lettres des options ; explication courte et pédagogique pour chaque question.\n"
        "Réponds UNIQUEMENT par un objet JSON valide, sans texte avant ou après et sans balises ```, "
        f"exactement au format suivant :\n{QUIZ_JSON_FORMAT}\n"
        "où \"bonne_reponse\" est l’indice (0 à 3) de la bonne option."
    )
