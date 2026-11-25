"""Scénarios de démonstration : chacun envoie de VRAIS messages à l'IA (aucune réponse pré-écrite)."""
from __future__ import annotations

from dataclasses import dataclass

from config import MODE_CORRIGER, MODE_DISCUTER, MODE_EXERCICES, MODE_QCM, MODE_RESUMER


@dataclass(frozen=True)
class Scenario:
    title: str
    discipline: str
    level: str
    mode: str
    steps: tuple[str, ...]  # plusieurs étapes = test de la conservation du contexte


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        "Mathématiques · Explication", "Mathématiques", "Licence 1", MODE_DISCUTER,
        ("Explique la différence entre convergence simple et convergence uniforme d’une suite de fonctions, "
         "avec un contre-exemple.",),
    ),
    Scenario(
        "Informatique · Contexte (2 messages)", "Informatique", "Licence 2", MODE_DISCUTER,
        ("Explique le principe du tri rapide (quicksort) et sa complexité moyenne.",
         "Et dans le pire des cas ? Donne un exemple d’entrée qui le provoque."),
    ),
    Scenario(
        "Chimie · Explication", "Chimie", "Licence 1", MODE_DISCUTER,
        ("Qu’est-ce que le principe de Le Chatelier ? Illustre-le avec la synthèse de l’ammoniac.",),
    ),
    Scenario(
        "Droit · Résumé de cours", "Droit", "Licence 2", MODE_RESUMER,
        ("La responsabilité civile délictuelle suppose trois conditions : un fait générateur (faute, fait des "
         "choses ou fait d’autrui), un dommage certain et direct, et un lien de causalité entre les deux. Elle "
         "oblige l’auteur du dommage à le réparer, en principe intégralement, en nature ou par équivalent. Le "
         "responsable peut s’exonérer en prouvant la force majeure, le fait d’un tiers ou la faute de la "
         "victime.",),
    ),
    Scenario(
        "Physique · Exercices", "Physique", "Licence 1", MODE_EXERCICES,
        ("les circuits RC (charge et décharge d’un condensateur)",),
    ),
    Scenario(
        "Économie · QCM interactif", "Économie", "Licence 1", MODE_QCM,
        ("l’élasticité-prix de la demande",),
    ),
    Scenario(
        "Biologie · Correction", "Biologie", "Licence 1", MODE_CORRIGER,
        ("Énoncé : comparez mitose et méiose.\n"
         "Ma réponse : la mitose produit 4 cellules haploïdes et la méiose 2 cellules diploïdes identiques. "
         "Les deux ont lieu dans toutes les cellules du corps.",),
    ),
    Scenario(
        "Langues · Correction d’un texte", "Langues", "Licence 1", MODE_CORRIGER,
        ("Consigne : rédigez 3 phrases en anglais sur vos dernières vacances.\n"
         "Ma réponse : Last summer I goed to Spain with my friends. We visited many museum and we eated "
         "paella every days. It was the better holiday of my life.",),
    ),
)
