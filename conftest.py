"""
Rend le code de chaque module importable pendant les tests, quel que soit le dossier de lancement.

Le registre du routeur fait le même travail en mode local : il lit les module.toml et ajoute
au chemin de Python les dossiers déclarés dans `pythonpath`. Une seule source de vérité.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src" / "back" / "gateway"))

from gateway.registry import add_module_paths, read_manifests  # noqa: E402

add_module_paths(read_manifests(profiles={"*"}))  # tous les profils : le labo (demo) a aussi ses tests
