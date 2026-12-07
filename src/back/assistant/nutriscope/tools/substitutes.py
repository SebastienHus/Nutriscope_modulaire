"""
Plugin ``substituer`` (TP 21) : le moteur de substitution du TP 16 exposé comme outil de l'assistant.

Arguments (objet JSON écrit par le modèle) :

| Argument | Type                       | Rôle                                                       |
| -------- | -------------------------- | ---------------------------------------------------------- |
| `code`   | texte, **obligatoire**     | code-barres du produit à remplacer (8 à 14 chiffres)       |
| `limite` | entier 1 à 5, facultatif   | nombre maximal de substituts (3 par défaut)                |
| `labels` | liste de noms, facultatif  | labels que **chaque** substitut doit avoir (« et en bio ? ») |

Noms de labels acceptés : les clés de ``substitution.LABELS`` (``organic``, ``vegan``, ``gluten_free``,
``fair_trade``...), écrites dans le schéma sous forme d'``enum`` pour que le modèle ne puisse pas en
inventer. Plusieurs labels = tous exigés (ET) : ``["organic", "vegan"]`` -> bio **et** vegan.

Différence avec les règles du moteur : ``suggest`` part des labels du produit **de départ** (un produit
vegan n'est remplacé que par du vegan). ``labels`` sert à exiger un label que le produit de départ
**n'a pas** (« je veux une version bio du Nutella »). Ces labels sont déclarés par les producteurs
(Open Food Facts) : ce n'est pas une garantie médicale (ex. sans gluten pour une personne cœliaque).

Aucun autre argument. Résultat :

    {"statut": "ok" | "aucun" | "introuvable" | "non_substituable",
     "produit": "<code demandé>",
     "substituts": [{"code", "nom", "marque", "nutriscore", "labels", "nutriments"}, ...],
     "raison": "<texte>"}             # seulement pour "non_substituable"

``nutriments`` : mêmes clés et mêmes valeurs que la fiche de ``chercher_produit`` (``kcal``, ``lipides``,
``satures``, ``sucres``, ``sel``, ``fibres``, ``proteines``, pour 100 g ; ``null`` = non renseigné). Ils
viennent du **même catalogue** que ``chercher_produit`` (``catalog.build_fiche``), pas du moteur : le
modèle compare deux fiches de même source, et le contrat du moteur (``OUTPUT_COLUMNS``, utilisé par
l'API) ne change pas. Sans ces valeurs, le modèle inventait des comparaisons (« moins sucré ») que la
revue des chiffres ne voit pas, faute de nombre. ``nutriments`` vaut ``null`` si le catalogue n'a pas
la fiche.

- ``aucun`` : le produit existe mais rien de mieux noté, d'assez proche et compatible (déjà A...) ;
- ``introuvable`` : code absent du catalogue (``ProductNotFoundError``) ;
- ``non_substituable`` : alcool, Nutri-Score absent, données incohérentes (``NotSubstitutableError``).

Pourquoi un code-barres et pas un nom : le modèle passe d'abord par ``chercher_produit``. Si le
nom est ambigu, c'est l'agent qui fait préciser l'utilisateur ; ce plugin ne choisit jamais un produit.

Le moteur (``SubstitutionEngine``, entraîné une fois au démarrage) arrive par
``ToolContext.extra["substitution"]`` : sans moteur, l'outil n'est pas proposé au modèle. Le catalogue
arrive par ``ToolContext.catalog`` (le même que ``chercher_produit``).
"""

from __future__ import annotations

import logging
import re
import time
import pandas as pd
from pathlib import Path
from typing import Any

from ..catalog import Catalog, build_fiche
from ..options import DATA_PATH
from ..substitution import LABELS, NotSubstitutableError, ProductNotFoundError, SubstitutionEngine
from .base import Tool, ToolContext, ToolError

log = logging.getLogger(__name__)

ALLOWED_ARGUMENTS = ("code", "limite", "labels")
DEFAULT_LIMIT = 3
MAX_LIMIT = 5
POOL = 50                          # substituts demandés au moteur avant le filtre de labels
LABEL_NAMES = tuple(LABELS)        # "vegan", "organic", ... : une seule source de vérité, le moteur
BARCODE = re.compile(r"^\d{8,13}$")
# Même fichier que les fiches du RAG : les codes rendus par chercher_produit existent aussi ici
DEFAULT_CATALOG = DATA_PATH / "clean" / "echantillon_france.csv"


class SubstituteTool(Tool):
    name = "substituer"
    description = (
        "Propose des produits comparables (même sous-catégorie, valeurs nutritionnelles proches) et mieux "
        "notés au Nutri-Score que le produit donné. Donner `code` : le code-barres exact, trouvé d'abord "
        "avec chercher_produit. `labels` seulement si l'utilisateur demande un label (ex. [\"organic\"] "
        "pour « en bio »). Statut `aucun` : rien de mieux dans le catalogue, le dire sans inventer de produit."
    )
    parameters = {
        "type": "object",
        "properties": {
            "code": {"type": "string", "description": "Code-barres exact du produit à remplacer, ex. « 3017620422003 »"},
            "limite": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT,
                       "description": "Nombre maximal de substituts (3 par défaut)"},
            "labels": {"type": "array", "items": {"type": "string", "enum": list(LABEL_NAMES)},
                       "description": "Labels exigés pour chaque substitut, ex. [\"organic\"] pour du bio"},
        },
        "required": ["code"],
        "additionalProperties": False,
    }

    def __init__(self, engine: SubstitutionEngine, catalog: Catalog | None = None):
        self.engine = engine
        self.catalog = catalog          # None : substituts sans nutriments (tests du moteur seul)

    def nutrients(self, code: str) -> dict[str, Any] | None:
        """Nutriments de la fiche ``chercher_produit`` du produit ``code``, ou None si pas de fiche."""
        if self.catalog is None:
            return None
        rows = self.catalog.find_by_code(code)
        return build_fiche(rows[0])["nutriments"] if rows else None

    def validate(self, arguments: dict[str, Any]) -> dict[str, Any]:
        unknown = sorted(set(arguments) - set(ALLOWED_ARGUMENTS))
        if unknown:
            raise ToolError(f"unknown argument(s): {', '.join(map(str, unknown))[:80]}; "
                            f"allowed: {', '.join(ALLOWED_ARGUMENTS)}")
        
        code = arguments.get("code")
        if not isinstance(code, str):
            raise ToolError("`code` must be a string of digits, e.g. \"3017620422003\"")
        code = re.sub(r"[\s-]", "", code)
        if not BARCODE.match(code):
            raise ToolError("`code` must contain 8 to 13 digits only")

        labels = arguments.get("labels") or []
        if not isinstance(labels, list):
            raise ToolError("`labels` must be a list.")
        if not all([isinstance(label, str) for label in labels]):
            raise ToolError("`labels` must be a list of strings.")
        if set(labels) - set(LABEL_NAMES): # un élément hors de LABEL_NAMES -> ToolError qui cite les noms acceptés (le modèle se corrige) ;
            raise ToolError(f"`labels` values must be contained in {', '.join(LABEL_NAMES)}")
        labels = list(dict.fromkeys(labels))

        limit = arguments.get("limite", DEFAULT_LIMIT)
        if limit is None:
            limit = DEFAULT_LIMIT
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise ToolError(f"`limite` must be an integer from 1 to {MAX_LIMIT}")
        if not 1 <= limit <= MAX_LIMIT:
            raise ToolError(f"`limite` = {limit} is out of bounds (1 to {MAX_LIMIT})")
        
        return {"code": code, "limite": limit, "labels": labels}

    def execute(self, arguments: dict[str, Any]) -> dict[str, Any]:
        labels = arguments["labels"]
        limit = arguments["limite"]
        try:
            result = self.engine.suggest(arguments["code"], n=POOL)
        except ProductNotFoundError:
            return {"statut": "introuvable", "produit": arguments["code"], "substituts": []}
        except NotSubstitutableError as exc:
            return {"statut": "non_substituable", "produit": arguments["code"], "substituts": [], "raison": str(exc)}

        if labels:
            cond = result["labels"].apply(lambda x: set(labels).issubset(x.split(", ")))
            result = result[cond]

        substitutes = [to_substitute(row, self.nutrients(row["code"])) for _, row in result.head(limit).iterrows()]

        return {
            "statut": "ok" if substitutes else "aucun",
            "produit": arguments["code"],
            "substituts": substitutes
        }
        


def to_substitute(row: pd.Series, nutrients: dict[str, Any] | None = None) -> dict[str, Any]:
    row = row[["code", "product_name", "brands", "nutriscore_grade", "labels"]]

    def clean(value):
        return None if pd.isna(value) else value

    grade = clean(row["nutriscore_grade"])
    return {
        "code": clean(row["code"]),
        "nom": clean(row["product_name"]),
        "marque": clean(row["brands"]),
        "nutriscore": grade.upper() if grade else None,     # majuscule, comme chercher_produit
        "labels": clean(row["labels"]) or None,             # Peut être un texte vide
        "nutriments": nutrients,                            # fiche chercher_produit, ou None
    }


def load_engine(path: Path = DEFAULT_CATALOG) -> SubstitutionEngine | None:
    if not path.exists():
        log.warning("Le chemin n'existe pas : `%s`", path)
        return None
    catalog = pd.read_csv(path, dtype={"code": str})
    
    start = time.perf_counter()
    engine = SubstitutionEngine().fit(catalog)
    elapsed = time.perf_counter() - start
    log.info("SubstitutionEngine().fit(catalog) - %.3fs", elapsed)

    return engine
    
    
def create_tool(context: ToolContext) -> SubstituteTool | None:
    engine = context.extra.get("substitution")
    if engine is None:
        return None
    return SubstituteTool(engine, context.catalog)
