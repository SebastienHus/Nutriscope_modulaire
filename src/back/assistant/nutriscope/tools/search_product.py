"""
Plugin ``chercher_produit`` : le seul outil dont le contrat est imposé (TP 18, repris aux TP 21 et 23).

Arguments (objet JSON écrit par le modèle) :

| Argument | Type                    | Rôle                                                    |
| -------- | ----------------------- | ------------------------------------------------------- |
| `nom`    | texte, facultatif       | nom ou partie du nom ; casse et accents ignorés         |
| `code`   | texte, facultatif       | code-barres exact ; prime sur `nom`                     |
| `limite` | entier 1 à 5, facultatif | nombre maximal de fiches renvoyées (3 par défaut)      |
| `details`| booléen, facultatif     | ajoute la liste d'ingrédients à chaque fiche (`ingredients`) |

Au moins `nom` ou `code` ; aucun autre argument. Les ingrédients ne viennent que sur demande : le
texte est long (``MAX_INGREDIENTS_CHARS`` au plus) et le contexte du modèle local est de 4 096 tokens. Résultat :

    {"statut": "ok" | "ambigu" | "introuvable", "total": <nombre trouvé>, "produits": [<fiche>, ...]}

Arguments invalides -> {"erreur": "<explication>"}, jamais d'exception. Une recherche trop vague
(plus de `catalog.MAX_MATCHES` produits, ex. « de ») rend aussi une erreur, qui demande de préciser
le nom : classer autant de produits dépasserait le délai de la base, et le contrat reste inchangé.
Le nom cherche aussi dans la marque (« prince lu » trouve les Prince de LU).

Homonymes : Open Food Facts a souvent plusieurs fiches pour un même produit (formats, pays). Si les
fiches dont le nom est **exactement** celui cherché partagent une marque et n'ont qu'un Nutri-Score
connu, c'est un seul produit pour l'utilisateur : statut ``ok``, avec la fiche la mieux renseignée
(« Nutella » n'est pas ambigu face à trois fiches « Nutella » de Nutella notées E ou non notées).
Deux Nutri-Scores différents restent ambigus. Sinon les homonymes sont
regroupés dans la liste des candidats, pour ne pas proposer trois fois le même choix.

Derrière l'outil, le catalogue hybride (``nutriscope.hybrid.HybridCatalog``, ADR 0009) : le RAG
traduit le nom en codes-barres (proximité sémantique, puis mots du nom, de la dénomination ou de la
marque), PostgreSQL rend les valeurs. Un code-barres est lu directement dans la base.
"""

from __future__ import annotations

import re
from typing import Any

from ..catalog import (SHEET_NUTRIENTS, Catalog, TooManyMatches, build_fiche, normalize_text,
                       readable_brands, search_words, to_number)
from .base import Tool, ToolContext, ToolError

ALLOWED_ARGUMENTS = ("nom", "code", "limite", "details")
DEFAULT_LIMIT = 3
MAX_LIMIT = 5
MAX_NAME_LENGTH = 120
MAX_INGREDIENTS_CHARS = 600     # au-delà, la liste est coupée (« … »)
BARCODE = re.compile(r"^\d{8,13}$")
HOMONYM_WINDOW = 20             # lignes examinées pour regrouper les homonymes (= retriever.CANDIDATES)


def homonym_key(row: dict[str, Any]) -> tuple:
    """Ce qui distingue deux produits pour l'utilisateur : nom, marques, Nutri-Score (casse et accents ignorés)."""
    name = " ".join(search_words(row.get("name") or ""))   # mêmes mots que la recherche (« B-ready » = « b ready »)
    brands = frozenset(normalize_text(brand) for brand in readable_brands(row.get("brands")))
    grade = (row.get("nutriscore_grade") or "").lower() or None
    return name, brands, grade


def completeness(row: dict[str, Any]) -> tuple[bool, int]:
    """Fiche de référence d'un produit : Nutri-Score connu, puis le plus de valeurs nutritionnelles."""
    return (bool(row.get("nutriscore_grade")),
            sum(to_number(row.get(column)) is not None for column in SHEET_NUTRIENTS.values()))


def same_product(keys: list[tuple]) -> bool:
    """Homonymes exacts = un seul produit : une marque commune à toutes les fiches qui en ont une
    (« Nutella » et « Nutella, Ferrero »), un seul Nutri-Score connu (une fiche sans note ne les
    sépare pas : elle est juste moins renseignée)."""
    brands = [key[1] for key in keys if key[1]]
    grades = {key[2] for key in keys if key[2]}
    return (not brands or bool(frozenset.intersection(*brands))) and len(grades) <= 1


def settle_homonyms(rows: list[dict[str, Any]], total: int,
                    words: list[str]) -> tuple[int, list[dict[str, Any]]]:
    """(total, lignes) : un seul produit si les noms exacts sont des homonymes ; sinon une ligne par
    produit distinct, dans l'ordre du catalogue (la mieux renseignée de chaque groupe)."""
    exact = [row for row in rows if homonym_key(row)[0] == " ".join(words)]
    if exact and same_product([homonym_key(row) for row in exact]):
        return 1, [max(exact, key=completeness)]                       # max : premier si égalité
    groups: dict[tuple, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(homonym_key(row), []).append(row)
    return total, [max(group, key=completeness) for group in groups.values()]


class SearchProductTool(Tool):
    name = "chercher_produit"
    description = (
        "Cherche des produits alimentaires dans le catalogue NutriScope (données Open Food Facts) et rend "
        "leur fiche : Nutri-Score et valeurs nutritionnelles pour 100 g. Donner `code` (code-barres exact, "
        "prioritaire) ou `nom` (nom ou partie du nom, marque possible). Statut `ambigu` : plusieurs produits, "
        "faire préciser l'utilisateur. Une valeur null est inconnue (jamais 0). `details` : ajoute les "
        "ingrédients, seulement si la question porte sur la composition."
    )
    parameters = {
        "type": "object",
        "properties": {
            "nom": {"type": "string", "description": "Nom ou partie du nom du produit, ex. « nutella »"},
            "code": {"type": "string", "description": "Code-barres exact (8 à 13 chiffres), ex. « 3017620422003 »"},
            "limite": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT,
                       "description": "Nombre maximal de fiches renvoyées (3 par défaut)"},
            "details": {"type": "boolean", "description": "true : ajoute la liste d'ingrédients"},
        },
        "additionalProperties": False,
    }

    def __init__(self, catalog: Catalog):
        self.catalog = catalog

    def validate(self, arguments: dict[str, Any]) -> dict[str, Any]:
        unknown = sorted(set(arguments) - set(ALLOWED_ARGUMENTS))
        if unknown:
            raise ToolError(f"unknown argument(s): {', '.join(map(str, unknown))[:80]}; "
                            f"allowed: {', '.join(ALLOWED_ARGUMENTS)}")

        name = arguments.get("nom")
        if name is not None:
            if not isinstance(name, str):
                raise ToolError("`nom` must be a string")
            name = name.strip() or None
            if name and len(name) > MAX_NAME_LENGTH:
                raise ToolError(f"`nom` too long (max {MAX_NAME_LENGTH} characters)")
            if name and not search_words(name):
                raise ToolError("`nom` contains no letter or digit")

        code = arguments.get("code")
        if code is not None:
            if not isinstance(code, str):
                raise ToolError("`code` must be a string of digits, e.g. \"3017620422003\"")
            code = re.sub(r"[\s-]", "", code) or None
            if code and not BARCODE.match(code):
                raise ToolError("`code` must contain 8 to 13 digits only")

        if not name and not code:
            raise ToolError("give at least `nom` or `code`")

        limit = arguments.get("limite", DEFAULT_LIMIT)
        if limit is None:
            limit = DEFAULT_LIMIT
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise ToolError(f"`limite` must be an integer from 1 to {MAX_LIMIT}")
        if not 1 <= limit <= MAX_LIMIT:
            raise ToolError(f"`limite` = {limit} is out of bounds (1 to {MAX_LIMIT})")

        details = arguments.get("details", False)
        if details is None:
            details = False
        if not isinstance(details, bool):
            raise ToolError("`details` must be true or false")
        return {"nom": name, "code": code, "limite": limit, "details": details}

    def execute(self, arguments: dict[str, Any]) -> dict[str, Any]:
        limit = arguments["limite"]
        if arguments["code"]:                       # le code-barres prime sur le nom
            rows = self.catalog.find_by_code(arguments["code"])
            total = len(rows)
        else:
            try:
                words = search_words(arguments["nom"])
                total, rows = self.catalog.search_by_name(words, max(limit, HOMONYM_WINDOW),
                                                          query=arguments["nom"])
            except TooManyMatches as exc:
                return {"erreur": f"`nom` is too vague ({exc}): add words, e.g. the brand or the product type"}
            total, rows = settle_homonyms(rows, total, words)
        products = [build_fiche(row, ingredients=arguments["details"]) for row in rows[:limit]]
        for fiche in products:
            text = fiche.get("ingredients")
            if text and len(text) > MAX_INGREDIENTS_CHARS:
                fiche["ingredients"] = text[:MAX_INGREDIENTS_CHARS].rstrip() + " …"
        status = "introuvable" if total == 0 else "ok" if total == 1 else "ambigu"
        return {"statut": status, "total": total, "produits": products}


def create_tool(context: ToolContext) -> SearchProductTool | None:
    return SearchProductTool(context.catalog) if context.catalog is not None else None
