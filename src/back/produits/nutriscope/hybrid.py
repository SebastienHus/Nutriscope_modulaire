"""
Le catalogue de l'assistant et du scanner (ADR 0009) : le RAG pour le texte, PostgreSQL pour les chiffres.

    question ──► modèle (arguments structurés) ──► RagIndex : texte -> codes-barres
                                                        │
                                                        ▼
                                  SqlCatalog : lignes, filtre Nutri-Score, seuils, tri ──► build_fiche

``HybridCatalog`` offre l'interface de ``nutriscope.catalog.Catalog`` (``find_by_code``,
``search_by_name``), plus ``list_products`` (``lister_produits``), ``search_documents``
(``chercher_document``) et ``closest_collection`` (aiguillage de l'agent).

- code-barres : lecture directe dans la base, sans le RAG ;
- nom : le RAG donne les codes dans l'ordre de pertinence (``RagIndex.search_codes``), la base rend
  leurs lignes dans cet ordre ;
- type de produit : le RAG donne tous les codes du type (``RagIndex.type_codes``), la base filtre et
  classe (``SqlCatalog.rank``).

Un code présent dans l'index mais absent de la base est ignoré : fiches et base viennent du même
nettoyé, l'étape ``sheets`` du pipeline doit suivre ``load_database``.
"""

from __future__ import annotations

from typing import Any

from .db.catalog import SqlCatalog
from .rag.retriever import RagIndex


class HybridCatalog:
    def __init__(self, index: RagIndex, sql: SqlCatalog):
        self.index = index
        self.sql = sql

    @classmethod
    def from_env(cls, engine=None) -> "HybridCatalog":
        """``engine`` : un ``Engine`` SQLAlchemy déjà créé (celui de l'API) ; à défaut, celui du pipeline."""
        return cls(RagIndex.from_env(), SqlCatalog(engine))

    # ------------------------------------------------------------------ interface Catalog

    def find_by_code(self, code: str) -> list[dict[str, Any]]:
        return self.sql.find_by_code(code)

    def search_by_name(self, words: list[str], limit: int, query: str | None = None) -> tuple[int, list[dict]]:
        """(nombre de produits retenus, ``limit`` premières lignes) ; au plus ``retriever.CANDIDATES``."""
        rows = self.sql.rows_by_codes(self.index.search_codes(words, query))
        return len(rows), rows[:limit]

    # ------------------------------------------------------------------ listes

    def list_products(self, words: list[str], query: str, grades: list[str] | None, sort: str,
                      descending: bool, limit: int, maxima: dict[str, float] | None = None,
                      minima: dict[str, float] | None = None) -> tuple[int, list[dict[str, Any]]]:
        """Produits du type (RAG), **puis** filtre Nutri-Score et seuils, tri sur ``sort`` (base)."""
        codes = self.index.type_codes(words, query)
        return self.sql.rank(codes, grades=grades, sort=sort, descending=descending, limit=limit,
                             maxima=maxima, minima=minima)

    # ------------------------------------------------------------------ documents et aiguillage

    def search_documents(self, question: str, limit: int):
        return self.index.search_documents(question, limit)

    def closest_collection(self, question: str) -> str:
        return self.index.closest_collection(question)
