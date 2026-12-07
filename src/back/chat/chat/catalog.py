"""
Catalogue interrogé par l'assistant : la seule source des chiffres qu'il a le droit de donner.

Au démarrage, on copie les colonnes utiles du catalogue nettoyé (pipeline TP 13) dans une
base DuckDB en mémoire, avec le nom déjà normalisé (minuscules, sans accents). Ensuite,
chaque recherche est une requête SQL d'une dizaine de millisecondes, même sur le million
de produits de l'extrait complet (mesuré : 0,75 s de chargement, ~10 ms par recherche).

Quel fichier ? Dans l'ordre :
1. la variable d'environnement `NUTRISCOPE_CATALOGUE` ;
2. le nettoyé le plus récent de l'extrait complet, `data/en-openfoodfacts-org-products/clean/` ;
3. à défaut, l'échantillon partagé `data-nutriscope/nutriscope_ml_sample.parquet` (30 041 produits).

Une valeur absente reste absente : la fiche contient `null`, jamais 0 ni une moyenne.
Le nettoyage n'impute rien (voir `cleaning.apply_missing_strategy`), on ne le fait pas ici non plus.

Données : © Open Food Facts contributors — ODbL.
"""

import math
import os
from pathlib import Path

import duckdb

from .config import ROOT_PATH

DATA_PATH = ROOT_PATH / "data"                       # sorties du pipeline (module donnees), lues seulement
SHARED_DATA_PATH = ROOT_PATH / "data-nutriscope"     # jeu partagé
CATALOG_ENV = "NUTRISCOPE_CATALOGUE"
FULL_CLEAN_DIR = DATA_PATH / "en-openfoodfacts-org-products" / "clean"
SAMPLE_CATALOG = SHARED_DATA_PATH / "nutriscope_ml_sample.parquet"

# Clé de la fiche (imposée par le contrat) → colonne Open Food Facts, valeurs pour 100 g
NUTRIENTS = {
    "kcal": "energy-kcal_100g",
    "lipides": "fat_100g",
    "satures": "saturated-fat_100g",
    "sucres": "sugars_100g",
    "sel": "salt_100g",
    "fibres": "fiber_100g",
    "proteines": "proteins_100g",
}
# Clés en plus, autorisées par le contrat ; prises seulement si la colonne existe
EXTRAS = {
    "marque": "brands",
    "rayon": "pnns_groups_1",
    "nova": "nova_group",
    "fruits_legumes": "fruits-vegetables-legumes_100g",
}
GRADES = ("a", "b", "c", "d", "e")    # tout le reste ("not-applicable", "unknown", vide) → null

# Repères « feux tricolores » de la Food Standards Agency (UK), pour 100 g d'aliment solide :
# (faible jusqu'à, élevé au-delà de). Ils donnent au modèle des mots ("élevé") tirés des
# données, pour expliquer un Nutri-Score sans calculer de points lui-même.
# Limite connue : les seuils des boissons sont deux fois plus bas, on ne les distingue pas.
LEVELS = {
    "lipides": (3.0, 17.5),
    "satures": (1.5, 5.0),
    "sucres": (5.0, 22.5),
    "sel": (0.3, 1.5),
}


def default_catalog_path() -> Path:
    """Fichier catalogue à charger quand on n'en précise pas (voir l'ordre en tête du module)."""
    if os.environ.get(CATALOG_ENV):
        return Path(os.environ[CATALOG_ENV])
    # Les noms finissent par la date AAAAMMJJ : l'ordre alphabétique est aussi l'ordre chronologique
    cleaned = sorted(FULL_CLEAN_DIR.glob("products_clean_*.parquet"))
    return cleaned[-1] if cleaned else SAMPLE_CATALOG


def _number(value) -> float | None:
    """Valeur numérique de la fiche : None (→ null en JSON) si absente, arrondie sinon."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    # 2 décimales : assez pour 100 g, et des nombres courts que le modèle recopie sans erreur
    return round(float(value), 2)


def _level(key: str, value: float | None) -> str | None:
    if value is None:
        return None
    low, high = LEVELS[key]
    return "faible" if value <= low else "élevé" if value > high else "moyen"


def to_card(row: dict) -> dict:
    """Ligne du catalogue → fiche au format du contrat `chercher_produit`."""
    nutrients = {key: _number(row.get(column)) for key, column in NUTRIENTS.items()}
    grade = row.get("nutriscore_grade")
    nutriscore = grade.upper() if grade in GRADES else None

    card = {
        "code": row["code"],
        "nom": row.get("product_name"),
        "nutriscore": nutriscore,
        "nutriments": nutrients,
        # Le modèle doit le dire à l'utilisateur : une partie de la fiche est inconnue
        "donnees_incompletes": nutriscore is None or any(v is None for v in nutrients.values()),
        "niveaux": {key: _level(key, nutrients[key]) for key in LEVELS},
    }
    for key, column in EXTRAS.items():
        if column in row:
            value = row[column]
            if isinstance(value, str) and value.strip().lower() in ("", "unknown"):
                value = None   # "unknown" est le bouche-trou d'Open Food Facts, pas une vraie valeur
            card[key] = _number(value) if key == "fruits_legumes" else value
    if card.get("nova") is not None:
        card["nova"] = int(card["nova"])
    return card


class Catalog:
    """Catalogue en mémoire, interrogé par nom ou par code-barres."""

    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else default_catalog_path()
        if not self.path.is_file():
            raise FileNotFoundError(
                f"Catalogue introuvable : {self.path}. Lancez le pipeline "
                f"(python -m nutriscope.pipeline clean_data --full) ou définissez {CATALOG_ENV}.")

        self._con = duckdb.connect()   # sans chemin : base en mémoire, rien n'est écrit sur disque
        available = {name for name, *_ in self._con.execute(
            "DESCRIBE SELECT * FROM read_parquet(?)", [str(self.path)]).fetchall()}
        required = {"code", "product_name", "nutriscore_grade", *NUTRIENTS.values()}
        if missing := required - available:
            raise ValueError(f"Colonnes absentes de {self.path.name} : {sorted(missing)}")

        optional = [c for c in [*EXTRAS.values(), "completeness"] if c in available]
        self.columns = ["code", "product_name", "nutriscore_grade", *NUTRIENTS.values(), *optional]
        # Les noms de colonnes viennent de nos constantes, jamais de l'utilisateur : le f-string
        # est sûr ici. Les VALEURS (chemin, texte cherché) passent toujours par des paramètres `?`.
        select = ", ".join(f'"{c}"' for c in self.columns)
        self._con.execute(
            f"CREATE TABLE produits AS SELECT {select}, "
            f"strip_accents(lower(product_name)) AS nom_norm FROM read_parquet(?)", [str(self.path)])
        self.size = self._con.execute("SELECT count(*) FROM produits").fetchone()[0]
        self._order = ("completeness DESC NULLS LAST, " if "completeness" in optional else "")

    def __len__(self) -> int:
        return self.size

    def _query(self, sql: str, params: list) -> list[dict]:
        # Un curseur par requête : une connexion DuckDB ne doit pas servir à deux threads à la
        # fois, or FastAPI traite les requêtes en parallèle. Le curseur partage la même base.
        cursor = self._con.cursor()
        try:
            result = cursor.execute(sql, params)
            names = [d[0] for d in result.description]
            return [dict(zip(names, values)) for values in result.fetchall()]
        finally:
            cursor.close()

    def search(self, name: str | None = None, code: str | None = None, limit: int = 3
               ) -> tuple[int, list[dict]]:
        """
        Renvoie (nombre total de produits trouvés, au plus `limit` fiches).

        - `code` : égalité exacte, et il prime sur `name` ;
        - `name` : chaque mot doit apparaître dans le nom, casse et accents ignorés
          ("nutella biscuits" trouve "Nutella Biscuits" et "Biscuits au Nutella").
        Classement : nom identique d'abord, puis nom qui commence pareil, puis fiche la plus
        complète, puis nom le plus court (le produit « de base » avant ses déclinaisons).
        """
        select = ", ".join(f'"{c}"' for c in self.columns)
        if code:
            rows = self._query(
                f"SELECT {select}, count(*) OVER () AS total FROM produits WHERE code = ? LIMIT ?",
                [code, limit])
        else:
            words = name.split()
            # Un `contains` par mot ; chaque mot est normalisé comme la colonne nom_norm
            where = " AND ".join("contains(nom_norm, strip_accents(lower(?)))" for _ in words)
            rows = self._query(
                f"SELECT {select}, count(*) OVER () AS total FROM produits WHERE {where} "
                f"ORDER BY nom_norm = strip_accents(lower(?)) DESC, "
                f"starts_with(nom_norm, strip_accents(lower(?))) DESC, "
                f"{self._order}length(nom_norm), code LIMIT ?",
                [*words, " ".join(words), " ".join(words), limit])
        total = rows[0]["total"] if rows else 0
        return total, [to_card(row) for row in rows]
