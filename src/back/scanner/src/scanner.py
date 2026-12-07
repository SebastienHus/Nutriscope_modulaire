"""
Point d'entrée attendu par les outils de l'atelier (outils/).

Les outils cherchent par défaut la fonction `scanner_etiquette` dans `src/scanner.py`.
Le vrai code est dans le paquet `scanner_etiquettes` : ce fichier ne fait que le pont.

Tant que `scanner_etiquette` n'existe pas encore (avant le palier 1), cet import échoue :
c'est normal.
"""

from scanner_etiquettes import scanner_etiquette  # noqa: F401
