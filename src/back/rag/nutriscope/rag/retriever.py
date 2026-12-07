"""
L'index vectoriel vu par les outils de l'assistant (ADR 0009) : il traduit du texte en codes-barres.

Les fiches du RAG ne portent que du texte (nom, dénomination, marques, labels, rayon) : aucune valeur
chiffrée. ``RagIndex`` rend donc des **codes**, et ``nutriscope.hybrid.HybridCatalog`` lit les lignes,
filtre et classe dans PostgreSQL (``nutriscope.db.catalog.SqlCatalog``). Il sert aussi
``chercher_document`` (``search_documents``) et l'aiguillage de l'agent (``closest_collection``).

Recherche par nom (``search_codes``), mesurée le 18/11/2026 sur l'index (docs/ia/rag.md) :

1. les ``CANDIDATES`` fiches les plus proches de la question (similarité cosinus) ;
2. parmi elles, celles dont le nom, la dénomination ou une marque contient **tous** les mots
   cherchés (``word_matches``), quel que soit leur score : un nom court comme « prince lu » obtient
   un score faible mais une correspondance exacte ; le nom exact passe en premier ;
3. sinon (faute de frappe, autre formulation), repli sémantique : les fiches à au moins
   ``NAME_THRESHOLD`` et à moins de ``NAME_MARGIN`` de la meilleure ;
4. rien au-dessus du seuil : aucun code.

Produits d'un type (``type_codes``), mesurée le 19/11/2026 :

1. correspondance par mots sur **toutes** les fiches : nom, dénomination, marques, labels (en
   français : « bio »), groupe PNNS et son libellé français (``CATEGORY_LABELS``). Chaque mot-clé
   donné par le modèle (``mots`` de ``lister_produits``) en mot entier, au singulier ou au pluriel :
   « biscuits » trouve « Biscuit nature » et les 461 « Biscuits and cakes » ; « chips » ne trouve ni
   « Archipel » ni « Chipolata », « eau » ne trouve pas « gâteau ». Les métadonnées de toutes les
   fiches sont gardées ``SHEETS_TTL_S`` secondes ;
2. sinon repli sémantique : ``LIST_CANDIDATES`` fiches, gardées à au moins ``NAME_THRESHOLD`` et à
   moins de ``LIST_MARGIN`` de la meilleure.

Le filtre Nutri-Score, les seuils et le tri se font ensuite dans la base, **sur les produits du type
trouvé** : sans produit bien noté, c'est ``introuvable``, jamais un autre type (jus de citron pour
« jus d'orange » noté B, mesuré quand le filtre précédait la recherche).
"""

from __future__ import annotations

import re
import time
from typing import Any, Callable

from ..catalog import normalize_text, word_matches
from ..corpus.embeddings import embed_model, embed_model_id, embed_query
from .search import Hit, query_collection
from .store import DOCUMENTS, SHEETS, chroma_client, open_collection

CANDIDATES = 20          # fiches examinées pour une recherche par nom
NAME_THRESHOLD = 0.5     # en dessous, une fiche n'est jamais retenue par le repli sémantique
NAME_MARGIN = 0.03       # repli sémantique : écart maximal avec la meilleure fiche
DOCUMENT_THRESHOLD = 0.5  # en dessous, un passage n'a pas de rapport avec la question
LIST_CANDIDATES = 50     # liste : fiches examinées par le repli sémantique
LIST_MARGIN = 0.05       # liste : écart maximal avec la meilleure fiche (repli sémantique)
SHEETS_TTL_S = 600       # métadonnées de toutes les fiches gardées en mémoire (suivent le pipeline)

Embedder = Callable[[str], list[float]]


def name_text(metadata: dict[str, Any]) -> str:
    """Ce qui désigne un produit : nom, dénomination et marques."""
    return " ".join(str(metadata.get(field) or "") for field in ("name", "generic_name", "brands"))


def matches_all_words(words: list[str], metadata: dict[str, Any]) -> bool:
    haystack = name_text(metadata)
    return all(word_matches(word, haystack) for word in words)


# Groupes PNNS (en anglais dans Open Food Facts) -> mots français cherchés avec le nom : sans eux,
# « céréales du petit-déjeuner » ne trouvait que 1 des 87 « Breakfast cereals ». Choisis pour ne pas
# déborder : « céréales » vise le petit-déjeuner (pas les pâtes et le riz, groupe « Cereals »), les
# fruits à coque ne répondent pas à « fruits ».
CATEGORY_LABELS = {
    "Sweets": "confiseries bonbons", "Biscuits and cakes": "biscuits gâteaux",
    "One-dish meals": "plats préparés", "Processed meat": "charcuterie",
    "Dressings and sauces": "sauces condiments", "Cereals": "féculents pâtes riz semoule",
    "Cheese": "fromages", "Fish and seafood": "poissons crustacés", "Meat": "viandes",
    "Chocolate products": "chocolats", "Vegetables": "légumes", "Milk and yogurt": "lait yaourts",
    "Fats": "matières grasses beurre huiles", "Sweetened beverages": "boissons sucrées sodas",
    "Bread": "pains", "Appetizers": "apéritifs chips crackers", "Teas and herbal teas and coffees": "thés tisanes cafés",
    "Fruits": "fruits", "Dairy desserts": "desserts lactés crèmes", "Breakfast cereals": "céréales petit-déjeuner",
    "Fruit juices": "jus de fruits", "Nuts": "oléagineux noix amandes", "Ice cream": "glaces",
    "Pastries": "viennoiseries pâtisseries", "Legumes": "légumineuses légumes secs",
    "Pizza pies and quiches": "pizzas tartes quiches", "Dried fruits": "fruits secs",
    "Artificially sweetened beverages": "boissons édulcorées sodas light", "Sandwiches": "sandwichs",
    "Soups": "soupes", "Alcoholic beverages": "boissons alcoolisées alcools", "Potatoes": "pommes de terre",
    "Plant-based milk substitutes": "boissons végétales", "Waters and flavored waters": "eaux",
    "Unsweetened beverages": "boissons", "Eggs": "oeufs œufs", "Baby milks": "laits infantiles",
    "Offals": "abats", "Fruit nectars": "nectars jus de fruits",
    # groupes larges (pnns_group_1) : seulement ceux qui ne débordent pas
    "Beverages": "boissons", "Milk and dairy products": "produits laitiers",
    "Cereals and potatoes": "féculents", "Sugary snacks": "produits sucrés",
    "Salty snacks": "snacks salés apéritifs",
}

def word_pattern(word: str) -> re.Pattern:
    """Mot entier, au singulier ou au pluriel : « biscuits » -> biscuit, biscuits ; « gateaux » ->
    gateau, gateaux. Les mots de 4 lettres au plus gardent leur forme (« jus », « eau »)."""
    stem = word[:-1] if len(word) > 4 and word[-1] in "sx" else word
    return re.compile(rf"\b{re.escape(stem)}[sx]?\b")


def matches_category(patterns: list[re.Pattern], metadata: dict[str, Any]) -> bool:
    """Nom, dénomination, marques, labels, groupe PNNS fin (anglais et français) et libellé français du
    groupe large (son nom anglais est trop large : « Fruits and vegetables » répondrait à « fruits »
    pour tous les légumes)."""
    group, broad = metadata.get("pnns_group_2"), metadata.get("pnns_group_1")
    haystack = normalize_text(" ".join(str(part or "") for part in (
        name_text(metadata), metadata.get("labels"), group, CATEGORY_LABELS.get(group), CATEGORY_LABELS.get(broad))))
    return all(pattern.search(haystack) for pattern in patterns)


class RagIndex:
    """Fiches et documents de l'index Chroma, interrogés par les outils de l'assistant."""

    def __init__(self, client=None, embedder: Embedder | None = None):
        self._client = client
        self._embedder = embedder
        self._collections: dict[str, Any] = {}
        self._sheets: tuple[float, list[dict[str, Any]]] | None = None

    @classmethod
    def from_env(cls) -> "RagIndex":
        return cls()

    # ------------------------------------------------------------------ accès paresseux

    def collection(self, name: str):
        """Ouverte au premier appel : construire l'assistant ne demande ni Chroma ni Ollama."""
        if name not in self._collections:
            self._client = self._client or chroma_client()
            self._collections[name] = open_collection(self._client, name, embed_model_id(), create=False)
        return self._collections[name]

    def embed(self, text: str) -> list[float]:
        return self._embedder(text) if self._embedder else embed_query(text, model=embed_model())

    def all_sheets(self) -> list[dict[str, Any]]:
        """Métadonnées de toutes les fiches, relues après ``SHEETS_TTL_S`` secondes."""
        if self._sheets is None or time.monotonic() - self._sheets[0] > SHEETS_TTL_S:
            self._sheets = (time.monotonic(), self.collection(SHEETS).get(include=["metadatas"])["metadatas"])
        return self._sheets[1]

    # ------------------------------------------------------------------ texte -> codes

    def search_codes(self, words: list[str], query: str | None = None) -> list[str]:
        """Codes des fiches qui désignent ce nom, les plus pertinentes d'abord (au plus ``CANDIDATES``) ;
        ``query`` : le nom tel qu'écrit (accents compris), à défaut les mots normalisés."""
        hits = query_collection(self.collection(SHEETS), SHEETS, self.embed(query or " ".join(words)),
                                CANDIDATES, None)
        kept = [hit for hit in hits if matches_all_words(words, hit.metadata)]
        if kept:
            full = " ".join(words)   # nom exact d'abord ; sinon l'ordre de proximité
            kept.sort(key=lambda hit: normalize_text(hit.metadata.get("name") or "") != full)
        else:
            above = [hit for hit in hits if hit.score >= NAME_THRESHOLD]
            kept = [hit for hit in above if hit.score >= above[0].score - NAME_MARGIN] if above else []
        return [str(hit.metadata["code"]) for hit in kept]

    def type_codes(self, words: list[str], query: str) -> list[str]:
        """Codes de tous les produits du type décrit par ``words`` (mots, sinon repli sémantique sur
        ``query``). Sans ordre utile : la base filtre et classe ensuite."""
        patterns = [word_pattern(word) for word in words]
        found = [metadata for metadata in self.all_sheets() if matches_category(patterns, metadata)]
        if not found:
            hits = query_collection(self.collection(SHEETS), SHEETS, self.embed(query), LIST_CANDIDATES, None)
            above = [hit for hit in hits if hit.score >= NAME_THRESHOLD]
            found = [hit.metadata for hit in above if hit.score >= above[0].score - LIST_MARGIN] if above else []
        return [str(metadata["code"]) for metadata in found]

    # ------------------------------------------------------------------ aiguillage

    def closest_collection(self, question: str) -> str:
        """``documents`` si un passage est plus proche de la question que toute fiche (et au-dessus de
        ``DOCUMENT_THRESHOLD``), sinon ``sheets``. Mesuré le 18/11/2026 sur 14 questions : écart
        documents - fiches de +0,15 à +0,27 pour les questions générales couvertes par les documents,
        de -0,02 à -0,27 pour les questions produit."""
        vector = self.embed(question)
        best = {}
        for name in (SHEETS, DOCUMENTS):
            hits = query_collection(self.collection(name), name, vector, 1, None)
            best[name] = hits[0].score if hits else -1.0
        if best[DOCUMENTS] >= DOCUMENT_THRESHOLD and best[DOCUMENTS] > best[SHEETS]:
            return DOCUMENTS
        return SHEETS

    # ------------------------------------------------------------------ documents

    def search_documents(self, question: str, limit: int) -> list[Hit]:
        """Passages des documents de référence à au moins ``DOCUMENT_THRESHOLD`` de la question."""
        hits = query_collection(self.collection(DOCUMENTS), DOCUMENTS, self.embed(question), limit, None)
        return [hit for hit in hits if hit.score >= DOCUMENT_THRESHOLD]
