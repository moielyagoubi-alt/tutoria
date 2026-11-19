"""Configuration centrale de TutorIA.

Ce module regroupe :
  * les constantes de l'application (disciplines, niveaux, modes pédagogiques) ;
  * le chargement des paramètres modifiables (modèle, longueurs, limites) ;
  * la lecture des secrets (clé API, code d'accès), UNIQUEMENT côté serveur.

Ordre de recherche d'une valeur :
    secrets Streamlit  ->  variables d'environnement (ou fichier .env en local)  ->  défaut.
Aucun secret n'est écrit dans le code.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

try:  # python-dotenv charge un éventuel fichier .env (usage local uniquement)
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # dépendance facultative : sans elle, seules les variables d'environnement comptent
    pass

# --------------------------------------------------------------------------- #
# Constantes de l'application
# --------------------------------------------------------------------------- #
APP_NAME = "TutorIA"

# Identifiant du modèle Claude utilisé par défaut. Il est modifiable SANS toucher au code :
# définissez ANTHROPIC_MODEL dans les secrets Streamlit ou dans le fichier .env.
# Les identifiants évoluent : vérifiez la liste à jour dans la documentation officielle
# d'Anthropic (https://docs.claude.com, rubrique « Models »).
DEFAULT_MODEL = "claude-sonnet-5-5"

OTHER_DISCIPLINE = "Autres disciplines"
DISCIPLINES = [
    "Informatique",
    "Mathématiques",
    "Physique",
    "Chimie",
    "Économie",
    "Gestion",
    "Droit",
    "Biologie",
    "Langues",
    OTHER_DISCIPLINE,
]
LEVELS = ["Licence 1", "Licence 2", "Licence 3", "Master 1", "Master 2"]

MODE_DISCUTER = "discuter"
MODE_RESUMER = "resumer"
MODE_EXERCICES = "exercices"
MODE_QCM = "qcm"
MODE_CORRIGER = "corriger"


@dataclass(frozen=True)
class ModeInfo:
    """Description d'un mode pédagogique (textes affichés dans l'interface)."""

    key: str
    label: str
    placeholder: str
    help: str


# L'ordre du dictionnaire est l'ordre d'affichage dans l'interface.
MODES: dict[str, ModeInfo] = {
    MODE_DISCUTER: ModeInfo(
        MODE_DISCUTER,
        "💬 Discuter",
        "Posez votre question de cours…",
        "Conversation pédagogique : posez vos questions, l’IA garde le contexte des échanges.",
    ),
    MODE_RESUMER: ModeInfo(
        MODE_RESUMER,
        "📝 Résumer",
        "Collez un cours ou indiquez un sujet à résumer…",
        "Résumé structuré : idée centrale, notions clés, formules, pièges et auto-évaluation.",
    ),
    MODE_EXERCICES: ModeInfo(
        MODE_EXERCICES,
        "✏️ Exercices",
        "Sujet des exercices (ex. : intégrales doubles, jointures SQL…)",
        "Trois exercices de difficulté croissante, sans corrigé, adaptés à votre niveau.",
    ),
    MODE_QCM: ModeInfo(
        MODE_QCM,
        "✅ QCM",
        "Thème du QCM (ex. : élasticité-prix, algorithmes de tri…)",
        "QCM interactif : vous répondez, le score est calculé automatiquement, les erreurs sont expliquées.",
    ),
    MODE_CORRIGER: ModeInfo(
        MODE_CORRIGER,
        "🔍 Corriger",
        "Collez l’énoncé puis votre réponse…",
        "Correction détaillée de votre réponse : verdict, erreurs expliquées, version corrigée.",
    ),
}


# --------------------------------------------------------------------------- #
# Paramètres modifiables
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Settings:
    """Paramètres d'exécution. Les secrets sont exclus de repr() pour ne jamais fuiter dans les logs."""

    api_key: Optional[str] = field(default=None, repr=False)
    access_code: Optional[str] = field(default=None, repr=False)
    model: str = DEFAULT_MODEL
    max_tokens: int = 1500            # longueur maximale d'une réponse (en tokens)
    quiz_max_tokens: int = 2500       # longueur maximale d'un QCM généré (JSON)
    quiz_questions: int = 5           # nombre de questions d'un QCM
    history_limit: int = 20           # nombre maximal de messages renvoyés à l'API
    max_history_chars: int = 60_000   # budget de caractères pour l'historique
    max_input_chars: int = 12_000     # longueur maximale d'un message d'étudiant
    max_requests_per_session: int = 60
    timeout_seconds: float = 60.0
    max_retries: int = 2              # nouvelles tentatives automatiques du SDK (429, 5xx, réseau)

    @property
    def has_api_key(self) -> bool:
        return bool(self.api_key)


_PLACEHOLDER_MARKERS = ("votre", "remplacer", "your-api-key", "your_api_key", "changeme", "xxxx")


def _lookup(name: str, *sources: Optional[Mapping[str, Any]]) -> Optional[str]:
    """Retourne la première valeur non vide trouvée pour `name` dans les sources données."""
    for source in sources:
        if source is None:
            continue
        try:
            value = source.get(name)
        except Exception:  # source inattendue : on l'ignore plutôt que de planter
            value = None
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


def _clean_secret(value: Optional[str]) -> Optional[str]:
    """Ignore les valeurs d'exemple copiées telles quelles depuis .env.example."""
    if not value:
        return None
    if value.startswith("sk-ant-"):  # forme d'une vraie clé : on la garde
        return value
    if any(marker in value.lower() for marker in _PLACEHOLDER_MARKERS):
        return None
    return value


def _as_int(value: Optional[str], default: int, minimum: int = 1) -> int:
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return number if number >= minimum else default


def _as_float(value: Optional[str], default: float, minimum: float = 1.0) -> float:
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return default
    return number if number >= minimum else default


def load_settings(
    secrets: Optional[Mapping[str, Any]] = None,
    env: Optional[Mapping[str, str]] = None,
) -> Settings:
    """Construit les paramètres à partir des secrets Streamlit puis de l'environnement."""
    env = os.environ if env is None else env

    def get(name: str) -> Optional[str]:
        return _lookup(name, secrets, env)

    return Settings(
        api_key=_clean_secret(get("ANTHROPIC_API_KEY")),
        access_code=get("TUTORIA_ACCESS_CODE"),
        model=get("ANTHROPIC_MODEL") or DEFAULT_MODEL,
        max_tokens=_as_int(get("TUTORIA_MAX_TOKENS"), 1500),
        quiz_max_tokens=_as_int(get("TUTORIA_QUIZ_MAX_TOKENS"), 2500),
        quiz_questions=_as_int(get("TUTORIA_QUIZ_QUESTIONS"), 5, minimum=3),
        history_limit=_as_int(get("TUTORIA_HISTORY_LIMIT"), 20, minimum=2),
        max_input_chars=_as_int(get("TUTORIA_MAX_INPUT_CHARS"), 12_000, minimum=100),
        max_requests_per_session=_as_int(get("TUTORIA_MAX_REQUESTS"), 60),
        timeout_seconds=_as_float(get("TUTORIA_TIMEOUT"), 60.0),
    )
