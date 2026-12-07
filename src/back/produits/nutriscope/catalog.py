"""
Accès en lecture seule au catalogue de produits, et fiche produit commune à tous les outils.

Répartition des rôles (ADR 0009) : **les chiffres viennent de PostgreSQL, le texte du RAG.**

- ``nutriscope.hybrid.HybridCatalog`` : le catalogue de l'assistant et du scanner. L'index du RAG
  (``nutriscope.rag.retriever.RagIndex``) traduit un nom ou un type de produit en codes-barres ; la
  base (``nutriscope.db.catalog.SqlCatalog``) rend les lignes, filtre et classe sur les valeurs ;
- ``InMemoryCatalog`` : une liste de lignes en mémoire, réservée aux tests unitaires et au
  développement hors ligne (jamais à la démonstration, qui se fait sur des données réelles).

Toutes rendent des lignes brutes (noms de colonnes de la base) ; ``build_fiche`` en fait la
fiche imposée par le contrat du TP 18. Une valeur inconnue vaut ``None``, jamais 0.

Marques et labels arrivent de la base sous forme de tags Open Food Facts (``xx:trader-joe-s``,
``en:no-palm-oil``) : ``readable_brands`` et ``readable_labels`` en font du texte lisible, pour la
fiche de l'outil comme pour la fiche du RAG.

Données : © Open Food Facts contributors — ODbL.
"""

from __future__ import annotations

import math
import re
from decimal import Decimal
from typing import Any, Iterable, Protocol

# ----------------------------------------------------------------------------
# Fiche produit
# ----------------------------------------------------------------------------

# Clé du contrat -> colonne de la base (table `nutrition`), valeurs pour 100 g
SHEET_NUTRIENTS = {
    "kcal": "energy_kcal_100g",
    "lipides": "fat_100g",
    "satures": "saturated_fat_100g",
    "sucres": "sugars_100g",
    "sel": "salt_100g",
    "fibres": "fiber_100g",
    "proteines": "proteins_100g",
}
# Valeurs en plus (hors contrat) : pour expliquer un score, et pour le scanner d'étiquettes
EXTRA_NUTRIENTS = {
    "kj": "energy_100g",
    "glucides": "carbohydrates_100g",
    "fruits_legumes_pct": "fruits_vegetables_legumes_100g",
}
GRADES = ("a", "b", "c", "d", "e")

DETAIL_COLUMNS = (
    "code", "name", "generic_name", "quantity", "ingredients_text", "pnns_group_1", "pnns_group_2", "brands", "labels",
    "nutriscore", "nutriscore_grade", "nova_group",
    *SHEET_NUTRIENTS.values(), *EXTRA_NUTRIENTS.values(),
)


def to_number(value: Any) -> float | None:
    """Valeur de la base -> float, ou None si inconnue (NULL, NaN, pas un nombre)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, (int, float)) and math.isfinite(value):
        return round(float(value), 3)
    return None


def _split_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return [str(part) for part in value if part]


# ----------------------------------------------------------------------------
# Tags Open Food Facts -> texte lisible (marques et labels)
# ----------------------------------------------------------------------------

# Un tag : préfixe de langue facultatif (« en: », « xx: »), minuscules, chiffres et tirets
_TAG = re.compile(r"^(?:[a-z]{2}:)?[a-z0-9]+(?:-[a-z0-9]+)*$")
_TAG_PREFIX = re.compile(r"^[a-z]{2}:")

# Labels les plus fréquents de l'échantillon, en français : ce sont ces mots que l'utilisateur
# écrit (« biscuits bio »), et que la recherche par mots du RAG doit retrouver. Les autres
# gardent leur tag, sans préfixe ni tirets (« en:carbon-footprint » -> « carbon footprint »).
LABEL_NAMES = {
    "organic": "bio", "eu-organic": "bio européen", "ab-agriculture-biologique": "AB agriculture biologique",
    "green-dot": "point vert", "made-in-france": "fabriqué en France", "triman": "Triman",
    "no-gluten": "sans gluten", "no-preservatives": "sans conservateurs", "vegetarian": "végétarien",
    "vegan": "végan", "eu-agriculture": "agriculture UE", "non-eu-agriculture": "agriculture non UE",
    "eu-non-eu-agriculture": "agriculture UE et non UE", "no-colorings": "sans colorants",
    "french-meat": "viande française", "no-added-sugar": "sans sucres ajoutés",
    "no-palm-oil": "sans huile de palme", "fair-trade": "commerce équitable", "french-pork": "porc français",
    "made-in-italy": "fabriqué en Italie", "fsc": "FSC", "no-artificial-flavors": "sans arômes artificiels",
    "french-milk": "lait français", "pgi": "IGP", "pdo": "AOP", "kosher": "casher", "halal": "halal",
    "no-lactose": "sans lactose", "transformed-in-france": "transformé en France", "sustainable": "durable",
    "french-poultry": "volaille française", "no-gmos": "sans OGM", "low-or-no-fat": "allégé en matières grasses",
    "no-fat": "sans matières grasses", "low-sugar": "faible teneur en sucres", "low-salt": "faible teneur en sel",
    "high-fibres": "riche en fibres", "source-of-fibre": "source de fibres", "high-proteins": "riche en protéines",
    "wholemeal": "complet", "label-rouge": "Label Rouge", "msc": "MSC pêche durable",
    "rainforest-alliance": "Rainforest Alliance", "free-range": "élevé en plein air",
}
# Labels écartés du texte : le Nutri-Score est un chiffre (il vient de la base, jamais d'un label),
# et les codes d'organismes certificateurs (« fr-bio-01 ») n'apprennent rien à l'utilisateur.
_HIDDEN_LABEL = re.compile(r"^(?:nutriscore(?:-grade-[a-e])?|[a-z]{2}-bio-\d+)$")


def tag_text(value: str) -> str:
    """Tag Open Food Facts -> texte : « xx:trader-joe-s » -> « trader joe s ». Une valeur qui
    n'est pas un tag (« Reflets De France », « Coca-Cola ») est rendue telle quelle."""
    value = value.strip()
    if not _TAG.match(value):
        return value
    return _TAG_PREFIX.sub("", value).replace("-", " ")


def readable_brands(value: Any) -> list[str]:
    """Marques (tags ou texte, liste ou « a, b ») -> noms lisibles, sans doublon, dans l'ordre."""
    return list(dict.fromkeys(text for text in map(tag_text, _split_list(value)) if text))


def readable_labels(value: Any) -> list[str]:
    """Labels (tags) -> libellés lisibles, en français pour les plus fréquents ; Nutri-Score et
    codes de certificateurs écartés."""
    labels = []
    for tag in (part.strip() for part in _split_list(value)):
        key = _TAG_PREFIX.sub("", tag)
        if _TAG.match(tag) and _HIDDEN_LABEL.match(key):
            continue
        labels.append(LABEL_NAMES.get(key) or tag_text(tag))
    return list(dict.fromkeys(label for label in labels if label))


def build_fiche(row: dict[str, Any], ingredients: bool = False) -> dict[str, Any]:
    """Ligne brute du catalogue -> fiche produit (contrat du TP 18, plus quelques clés en plus).

    ``ingredients`` : ajoute la liste d'ingrédients (texte d'Open Food Facts, ``None`` si absente).
    Elle est longue : l'assistant ne la demande que si la question en a besoin (``details``)."""
    nutrients = {key: to_number(row.get(column)) for key, column in SHEET_NUTRIENTS.items()}
    grade = row.get("nutriscore_grade")
    grade = grade.upper() if isinstance(grade, str) and grade.lower() in GRADES else None
    points = row.get("nutriscore")
    nova = row.get("nova_group")
    fiche = {
        "code": str(row["code"]),
        "nom": row.get("name"),
        "marque": ", ".join(readable_brands(row.get("brands"))) or None,
        "nutriscore": grade,
        "nutriments": nutrients,
        "donnees_incompletes": grade is None or any(v is None for v in nutrients.values()),
        # Clés en plus, permises par le contrat
        "denomination": row.get("generic_name") or None,
        "score_nutriscore": int(points) if to_number(points) is not None else None,
        "nutriments_complementaires": {key: to_number(row.get(column)) for key, column in EXTRA_NUTRIENTS.items()},
        "rayon": row.get("pnns_group_1"),
        "categorie": row.get("pnns_group_2"),
        "quantite": row.get("quantity"),
        "nova": int(nova) if to_number(nova) is not None else None,
        "labels": readable_labels(row.get("labels")),
    }
    if ingredients:
        fiche["ingredients"] = row.get("ingredients_text") or None
    return fiche


# ----------------------------------------------------------------------------
# Normalisation du texte (casse et accents ignorés), identique en Python et en SQL
# ----------------------------------------------------------------------------

_ACCENT_GROUPS = {"a": "àáâãäåā", "c": "çćč", "e": "èéêëēėę", "i": "ìíîïī", "n": "ñń", "o": "òóôõöøōœ",
                  "u": "ùúûüū", "y": "ýÿ", "z": "ž"}
_ACCENTED = "".join(_ACCENT_GROUPS.values())
_PLAIN = "".join(plain * len(accented) for plain, accented in _ACCENT_GROUPS.items())
_TRANSLATION = str.maketrans(_ACCENTED, _PLAIN)
_WORD = re.compile(r"[a-z0-9]+")
MAX_SEARCH_WORDS = 8
# Un mot d'au moins 3 caractères est cherché n'importe où dans le texte (« tella » trouve « Nutella »,
# index trigrammes pg_trgm). Plus court, il n'a pas de trigramme : il doit alors commencer un mot
# (« lu » trouve « LU Prince » et « Lulu », pas « Valu »), recherche servie par l'index plein texte.
SHORT_WORD_LENGTH = 3
# Au-delà, la recherche est trop vague : classer des dizaines de milliers de produits dépasserait le
# délai par requête, et aucun utilisateur ne choisit parmi eux. Mesuré sur l'extrait complet :
# « eau » (15 522 produits) 1,8 s, « chocolat » (39 930) 2,4 s, « de » (200 059) 4 s.
MAX_MATCHES = 20_000


class TooManyMatches(Exception):
    """Recherche trop vague : plus de ``MAX_MATCHES`` produits correspondent."""

    def __init__(self, at_least: int):
        super().__init__(f"more than {at_least} matching products")
        self.at_least = at_least


def normalize_text(text: str) -> str:
    """
    Minuscules, accents retirés : même correspondance que la fonction SQL ``normalize_text``
    construite à partir des mêmes tables (``nutriscope/db/sql_objects.py``), sur laquelle portent les index de recherche.
    """
    return text.lower().translate(_TRANSLATION)


def is_short_word(word: str) -> bool:
    """Mot trop court pour une recherche par sous-chaîne : il doit commencer un mot du texte."""
    return len(word) < SHORT_WORD_LENGTH


def word_matches(word: str, text: str) -> bool:
    """``word`` (déjà normalisé) figure dans ``text`` : sous-chaîne, ou début de mot s'il est court."""
    text = normalize_text(text)
    if is_short_word(word):
        return any(token.startswith(word) for token in _WORD.findall(text))
    return word in text


def search_words(text: str) -> list[str]:
    """Mots distincts d'une recherche (lettres et chiffres seulement, donc sans danger dans un motif LIKE)."""
    return list(dict.fromkeys(_WORD.findall(normalize_text(text))))[:MAX_SEARCH_WORDS]   # sans doublon


def code_variants(code: str) -> list[str]:
    """Un UPC-A à 12 chiffres est aussi stocké comme un EAN à 13 chiffres précédé d'un zéro, et inversement."""
    variants = [code]
    if len(code) == 12:
        variants.append("0" + code)
    elif len(code) == 13 and code.startswith("0"):
        variants.append(code[1:])
    return variants


# ----------------------------------------------------------------------------
# Interface du catalogue
# ----------------------------------------------------------------------------

class Catalog(Protocol):
    def find_by_code(self, code: str) -> list[dict[str, Any]]:
        """Lignes dont le code-barres est ``code`` (0 ou 1 en pratique)."""

    def search_by_name(self, words: list[str], limit: int,
                       query: str | None = None) -> tuple[int, list[dict[str, Any]]]:
        """
        (nombre total de produits trouvés, ``limit`` meilleures lignes). Chaque mot doit figurer
        dans le nom ou une marque (``word_matches`` : sous-chaîne, ou début de mot s'il est court).
        Peut lever ``TooManyMatches`` (recherche trop vague). ``query`` : le nom tel qu'écrit,
        accents compris (vectorisé par la recherche sémantique).
        """


def _rank_key(row: dict[str, Any], full: str) -> tuple:
    """
    Ordre des résultats : nom exact, puis nom qui commence par la recherche, puis
    Nutri-Score connu, puis fiche la plus complète (entre homonymes, la fiche de référence d'un
    produit est bien mieux renseignée que ses doublons), puis nom le plus court et code.
    """
    name = normalize_text(row.get("name") or "")
    grade = row.get("nutriscore_grade")
    completeness = to_number(row.get("completeness"))
    return (name != full, not name.startswith(full), grade not in GRADES,
            -(completeness if completeness is not None else -1.0), len(name), str(row["code"]))


class InMemoryCatalog:
    """Catalogue en mémoire. Réservé aux tests unitaires et au développement hors ligne."""

    def __init__(self, rows: Iterable[dict[str, Any]]):
        self.rows = [dict(row) for row in rows]

    def find_by_code(self, code: str) -> list[dict[str, Any]]:
        variants = set(code_variants(code))
        return [row for row in self.rows if str(row["code"]) in variants]

    def search_by_name(self, words: list[str], limit: int,
                       query: str | None = None) -> tuple[int, list[dict[str, Any]]]:
        def haystack(row):
            brands = " ".join(readable_brands(row.get("brands")))
            return normalize_text(f"{row.get('name') or ''} {row.get('generic_name') or ''} {brands}")

        matches = [row for row in self.rows if all(word_matches(word, haystack(row)) for word in words)]
        if len(matches) > MAX_MATCHES:
            raise TooManyMatches(MAX_MATCHES)
        matches.sort(key=lambda row: _rank_key(row, " ".join(words)))
        return len(matches), matches[:limit]


def default_catalog() -> Catalog:
    """Le catalogue de l'assistant et du scanner : codes trouvés par le RAG, lignes lues dans
    PostgreSQL (ADR 0009). Paresseux : ni Chroma, ni Ollama, ni la base ne sont joints ici."""
    from .hybrid import HybridCatalog

    return HybridCatalog.from_env()
