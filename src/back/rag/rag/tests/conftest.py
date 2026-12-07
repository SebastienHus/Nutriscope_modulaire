"""
Rend le module rag importable pendant les tests, quel que soit le dossier de lancement.

Le module vit à la racine du dépôt (rag/) : on ajoute cette racine au chemin de recherche
de Python. Le package nutriscope, lui, est trouvé grâce à pythonpath = ["src"] (pyproject.toml).
"""

import sys
from pathlib import Path

RACINE_DEPOT = Path(__file__).resolve().parents[2]
if str(RACINE_DEPOT) not in sys.path:
    sys.path.insert(0, str(RACINE_DEPOT))
