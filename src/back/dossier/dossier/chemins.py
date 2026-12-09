"""Où le dossier lit et écrit. Tout est relatif au dossier du module, sauf la racine du dépôt."""

import os
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1]             # src/back/dossier
RACINE = Path(os.getenv("DOSSIER_RACINE", MODULE.parents[2]))  # la racine du dépôt
MODULES = RACINE / "src" / "back"                         # un dossier par module

SOURCES = MODULE / "sources"
OFFICIEL = SOURCES / "officiel"      # généré par dossier.textes : ne pas modifier à la main
CLAIR = SOURCES / "clair"            # écrit par nous : l'explication en langage courant
REGLES = MODULE / "regles.toml"
CARTE = MODULE / "carte.toml"        # l'architecture dessinée, et les composants qui ne sont pas des modules
GABARIT = MODULE / "dossier" / "carte.html"
PROJET = MODULE / "projet.toml"      # le plan du projet : tâches, durées, dépendances (page « Gestion de projet »)

# Le rapport de la dernière vérification des preuves (tests, sondes, fraîcheur) : jamais dans git
RAPPORT = Path(os.getenv("DOSSIER_RAPPORT", MODULE / ".verification" / "rapport.json"))
