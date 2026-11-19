"""Tests de TutorIA.

`support` prépare l'environnement de test : si le vrai SDK `anthropic` n'est pas installé,
un faux module minimal (fake_anthropic) est utilisé ; sinon c'est le vrai SDK qui sert.
"""
from tests import support  # noqa: F401  (doit être importé avant `chatbot`)

import logging

# Évite que les journaux d'erreurs volontaires des tests s'affichent dans la console.
logging.getLogger("tutoria").addHandler(logging.NullHandler())
