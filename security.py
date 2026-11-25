"""Outils de sécurité : masquage des secrets et vérification du code d'accès.

La clé API reste côté serveur. Ce module garantit en plus qu'elle ne peut pas
apparaître par accident dans un message d'erreur ou dans un journal.
"""
from __future__ import annotations

import hmac
import re
from typing import Optional

MASK = "[clé masquée]"

# Forme générale d'une clé Anthropic (sk-ant-...). Sert de filet de sécurité
# même si la valeur exacte de la clé n'est pas connue de l'appelant.
_KEY_PATTERN = re.compile(r"sk-ant-[A-Za-z0-9_\-]{6,}")


def redact(text: object, *secrets: Optional[str]) -> str:
    """Remplace toute occurrence des secrets (et de motifs de clé) par un masque."""
    result = str(text)
    for secret in secrets:
        if secret and len(secret) >= 6:
            result = result.replace(secret, MASK)
    return _KEY_PATTERN.sub(MASK, result)


def verify_access_code(provided: Optional[str], expected: Optional[str]) -> bool:
    """Compare le code saisi au code attendu en temps constant.

    Si aucun code n'est attendu (application ouverte), l'accès est autorisé.
    """
    if not expected:
        return True
    if provided is None:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))
