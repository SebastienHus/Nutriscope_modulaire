"""
Le catalogue PostgreSQL vu par les outils de l'assistant : **les chiffres viennent d'ici** (ADR 0009).

L'index du RAG ne sait que traduire un nom ou un type de produit en codes-barres ; ``SqlCatalog``
rend les lignes de ces codes (format de ``nutriscope.catalog.build_fiche``), et c'est la base qui
filtre (Nutri-Score, seuils sur les valeurs pour 100 g) et classe. Les requêtes passent par l'ORM
(``nutriscope.db.models``), valeurs toujours en paramètres liés.

Exemple ::

    sql = SqlCatalog.from_env()                     # identifiants du pipeline, base de options.ini
    sql.find_by_code("3017620422003")[0]["name"]    # 'Nutella'
    sql.rank(["111", "222"], grades=["a", "b"], sort="sugars_100g", descending=False, limit=5)

Une valeur inconnue (NULL) ne passe jamais un seuil (« moins de 5 g de sucres » n'est pas
démontré) et se classe en dernier.
"""

from __future__ import annotations

from typing import Any, Iterable

from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, contains_eager

from ..catalog import EXTRA_NUTRIENTS, SHEET_NUTRIENTS, code_variants
from .models import Nutrition, Product, Score

# Au-delà, la liste de codes donnée par le RAG est tronquée (paramètres liés d'une requête) :
# l'échantillon compte 5 316 produits, l'index est plafonné à 50 000 fiches par le pipeline.
MAX_CODES = 20_000

# Champ de tri ou de seuil -> colonne : score Nutri-Score, ou une valeur pour 100 g
SORT_COLUMNS = {
    "nutriscore_score": Score.nutriscore,
    **{column: getattr(Nutrition, column) for column in (*SHEET_NUTRIENTS.values(), *EXTRA_NUTRIENTS.values())},
}


class SqlCatalog:
    """Lignes du catalogue lues dans PostgreSQL (ou SQLite dans les tests)."""

    def __init__(self, engine: Engine | None = None):
        self._engine = engine

    @classmethod
    def from_env(cls) -> "SqlCatalog":
        return cls()

    @property
    def engine(self) -> Engine:
        """Créé au premier appel : construire l'assistant ne demande pas la base."""
        if self._engine is None:
            from ..options import CONFIG, db_credentials
            from .url import database_url

            credentials = db_credentials()
            if credentials is None:
                raise RuntimeError("PostgreSQL password not found (POSTGRES_PASSWORD or secrets/db_password.txt)")
            self._engine = create_engine(database_url(CONFIG["database"]["name"], **credentials),
                                         pool_pre_ping=True)
        return self._engine

    # ------------------------------------------------------------------ lectures

    def find_by_code(self, code: str) -> list[dict[str, Any]]:
        """Le produit dont le code-barres est ``code`` (variantes UPC-A / EAN-13 comprises, code exact d'abord)."""
        query = (select(Product).where(Product.code.in_(code_variants(code)))
                 .order_by((Product.code == code).desc()).limit(1))
        with Session(self.engine) as session:
            return [product.to_row() for product in session.scalars(query)]

    def rows_by_codes(self, codes: Iterable[str]) -> list[dict[str, Any]]:
        """Lignes des produits ``codes``, **dans l'ordre donné** (celui du RAG) ; un code absent de
        la base est ignoré (fiches et base désynchronisées : relancer ``sheets`` après ``load_database``)."""
        codes = list(dict.fromkeys(codes))[:MAX_CODES]
        if not codes:
            return []
        with Session(self.engine) as session:
            found = {product.code: product.to_row()
                     for product in session.scalars(select(Product).where(Product.code.in_(codes)))}
        return [found[code] for code in codes if code in found]

    def rank(self, codes: Iterable[str], *, grades: list[str] | None = None, sort: str = "nutriscore_score",
             descending: bool = False, limit: int = 5, maxima: dict[str, float] | None = None,
             minima: dict[str, float] | None = None) -> tuple[int, list[dict[str, Any]]]:
        """(nombre de produits retenus, ``limit`` premières lignes) parmi ``codes`` : filtre Nutri-Score
        (lettres permises), seuils ``maxima`` / ``minima`` (champ -> valeur), tri sur ``sort``.

        Ordre : valeur de ``sort`` (inconnue en dernier), puis meilleur score Nutri-Score, puis nom, puis code."""
        codes = list(dict.fromkeys(codes))[:MAX_CODES]
        if not codes:
            return 0, []
        if sort not in SORT_COLUMNS:
            raise ValueError(f"unknown sort field: {sort}")
        conditions = [Product.code.in_(codes)]
        if grades is not None:
            conditions.append(Score.nutriscore_grade.in_(grades))
        for field, value in (maxima or {}).items():
            conditions.append(SORT_COLUMNS[field] <= value)    # NULL <= x est NULL : produit écarté
        for field, value in (minima or {}).items():
            conditions.append(SORT_COLUMNS[field] >= value)

        column = SORT_COLUMNS[sort]
        order = column.desc() if descending else column.asc()
        query = (select(Product)
                 .outerjoin(Product.nutrition).outerjoin(Product.score)
                 .options(contains_eager(Product.nutrition), contains_eager(Product.score))
                 .where(*conditions)
                 .order_by(order.nulls_last(), Score.nutriscore.asc().nulls_last(), Product.name, Product.code)
                 .limit(limit))
        count = (select(func.count()).select_from(Product)
                 .outerjoin(Product.nutrition).outerjoin(Product.score).where(*conditions))
        with Session(self.engine) as session:
            total = session.scalar(count)
            rows = [product.to_row() for product in session.scalars(query).unique()]
        return total, rows
