"""Service des substituts : le moteur ``nutriscope.substitution.SubstitutionEngine``, traduit pour l'API.

Le moteur est ajusté **une fois**, au démarrage (``main.py``), sur **tout le catalogue PostgreSQL** :
la même source que ``GET /products/{code}``. Un produit qui a une fiche a donc aussi des substituts,
et chaque substitut proposé a sa fiche. Le même moteur est passé à l'outil ``substituer`` de
l'assistant : l'API et l'assistant proposent les mêmes substituts.

Coût mesuré sur la base complète (≈ 1 M produits) : lecture ≈ 20 s, ajustement ≈ 70 s, ≈ 600 Mo de
mémoire en plus. D'où la limite mémoire et le ``start_period`` du service ``api`` (``compose.yml``).
Le catalogue n'est pas relu ensuite : un rechargement de la base demande un redémarrage de l'API.

Ses erreurs deviennent des erreurs métier :
- ``ProductNotFoundError`` → ``NotFoundError`` (404) ;
- ``NotSubstitutableError`` (boisson alcoolisée, pas de Nutri-Score, valeurs incohérentes) →
  ``BusinessRuleError`` (422) ;
- moteur absent (base injoignable au démarrage) → ``ServiceUnavailableError`` (503).
"""

from __future__ import annotations

import logging
import math
import time
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.engine import Engine

from nutriscope.catalog import code_variants
from nutriscope.clustering import AISLE_COL, GROUP_COL
from nutriscope.db.models import Brand, Label, Nutrition, Product, Score, products_brands, products_labels
from nutriscope.substitution import (BRANDS_COL, CODE_COL, GRADE_COL, LABELS_COL, NAME_COL,
                                     NotSubstitutableError, ProductNotFoundError, SubstitutionEngine)
from nutriscope_api.core.errors import BusinessRuleError, NotFoundError, ServiceUnavailableError

log = logging.getLogger("nutriscope_api")

# Colonnes de la base -> noms attendus par le moteur (ceux du CSV Open Food Facts nettoyé)
CATALOG_COLUMNS = {
    CODE_COL: Product.code,
    NAME_COL: Product.name,
    AISLE_COL: Product.pnns_group_1,
    GROUP_COL: Product.pnns_group_2,
    GRADE_COL: Score.nutriscore_grade,
    "energy-kcal_100g": Nutrition.energy_kcal_100g,
    "fat_100g": Nutrition.fat_100g,
    "saturated-fat_100g": Nutrition.saturated_fat_100g,
    "carbohydrates_100g": Nutrition.carbohydrates_100g,
    "sugars_100g": Nutrition.sugars_100g,
    "proteins_100g": Nutrition.proteins_100g,
    "salt_100g": Nutrition.salt_100g,
    "fiber_100g": Nutrition.fiber_100g,
}


def load_catalog(engine: Engine) -> pd.DataFrame:
    """Tous les produits de la base, une ligne par produit, sous les noms de colonnes du moteur.

    Trois requêtes ORM (produits avec score et nutrition, puis marques, puis labels) plutôt qu'une
    agrégation SQL : ``string_agg`` n'existe pas sous SQLite (tests). Les marques et les labels
    (tags ``en:organic``…) sont joints par des virgules, comme dans le CSV Open Food Facts.
    """
    products = select(*(column.label(name) for name, column in CATALOG_COLUMNS.items()))         .outerjoin(Score).outerjoin(Nutrition)
    brands = select(products_brands.c.product_code, Brand.name).join(Brand)
    labels = select(products_labels.c.product_code, Label.name).join(Label)
    with engine.connect() as connection:
        catalog = pd.read_sql(products, connection)
        brand_names = pd.read_sql(brands, connection)
        label_tags = pd.read_sql(labels, connection)
    catalog[BRANDS_COL] = catalog[CODE_COL].map(brand_names.groupby("product_code")["name"].agg(", ".join))
    catalog[LABELS_COL] = catalog[CODE_COL].map(label_tags.groupby("product_code")["name"].agg(",".join))
    return catalog


def build_engine(engine: Engine) -> SubstitutionEngine | None:
    """Le moteur ajusté sur le catalogue de la base, ou ``None`` si elle est injoignable (les routes répondront 503)."""
    try:
        started = time.perf_counter()
        catalog = load_catalog(engine)
        loaded_s = time.perf_counter() - started
        substitution = SubstitutionEngine().fit(catalog)
    except Exception:  # base arrêtée, schéma absent… : l'API démarre quand même, sans substituts
        log.exception("Moteur de substitution non ajusté : catalogue PostgreSQL illisible")
        return None
    log.info("Moteur de substitution ajusté", extra={"extra_fields": {
        "products": len(catalog), "kept": len(substitution.catalog_),
        "load_s": round(loaded_s, 1), "fit_s": round(time.perf_counter() - started - loaded_s, 1)}})
    return substitution


def _clean(value: Any) -> Any:
    """NaN (pandas) → None, pour que le JSON dise ``null``."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return value


def suggest(engine: SubstitutionEngine | None, code: str, n: int) -> dict[str, Any]:
    """Jusqu'à ``n`` substituts mieux notés pour ``code`` (champs de ``SubstitutesDTO``)."""
    if engine is None:
        raise ServiceUnavailableError("Moteur de substitution indisponible (catalogue PostgreSQL illisible au démarrage)")
    table = None
    # La base stocke un UPC-A sous sa forme EAN-13 (« 0 » devant) : un code saisi à 12 chiffres est
    # essayé sous ses deux formes, comme pour la fiche (code_variants)
    for variant in code_variants(code):
        try:
            table = engine.suggest(variant, n=n)
            break
        except ProductNotFoundError:
            continue
        except NotSubstitutableError as error:
            raise BusinessRuleError(f"Pas de substitution possible pour {code} : {error}") from None
    if table is None:
        raise NotFoundError(f"Produit {code} absent du catalogue de substitution")

    substitutes = []
    for row in table.to_dict("records"):
        grade = _clean(row[GRADE_COL])
        labels = _clean(row["labels"]) or ""
        substitutes.append({
            "rang": int(row["rank"]),
            "code": str(row[CODE_COL]),
            "nom": _clean(row[NAME_COL]),
            "marque": _clean(row[BRANDS_COL]),
            "nutriscore": grade.upper() if isinstance(grade, str) else None,
            "distance": round(float(row["distance"]), 3),
            "labels": [label.strip() for label in labels.split(",") if label.strip()],
            "labels_partages": int(row["shared_labels"]),
        })
    return {"code": code, "substituts": substitutes}
