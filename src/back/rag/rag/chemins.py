"""
Tous les chemins du module RAG, au même endroit.

Règle du module : tout ce dont il a besoin et tout ce qu'il produit vit dans le dossier rag/.
La seule chose qu'il prend dehors, c'est le catalogue nettoyé du projet (lu par
chat.catalog) : c'est son point de branchement sur le reste du projet.

    rag/
    ├── data/            (ignoré par git, régénérable)
    │   ├── corpus/fiches/   les fiches texte + metadonnees.jsonl   (étape 1)
    │   └── index/           la base Chroma                         (étape 4)
    ├── eval/questions.csv   les questions de référence             (étape 6)
    ├── resultats/           les mesures et les chiffres des notebooks
    ├── notebooks/           un notebook par étape + l'agrégateur 00
    └── tests/
"""

from pathlib import Path

DOSSIER_MODULE = Path(__file__).resolve().parent   # rag/
RACINE_DEPOT = DOSSIER_MODULE.parents[3]            # src/back/rag/rag → la racine du dépôt (pour le .env)

DOSSIER_DONNEES = DOSSIER_MODULE / "data"
DOSSIER_FICHES = DOSSIER_DONNEES / "corpus" / "fiches"
CHEMIN_INDEX = DOSSIER_DONNEES / "index"

CHEMIN_QUESTIONS = DOSSIER_MODULE / "eval" / "questions.csv"

DOSSIER_RESULTATS = DOSSIER_MODULE / "resultats"
CHEMIN_RETRIEVAL = DOSSIER_RESULTATS / "retrieval_fiches.csv"
DOSSIER_RESULTATS_NOTEBOOKS = DOSSIER_RESULTATS / "notebooks"

DOSSIER_NOTEBOOKS = DOSSIER_MODULE / "notebooks"
