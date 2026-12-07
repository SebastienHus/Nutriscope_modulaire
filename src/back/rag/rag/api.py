"""
Routes du RAG : la recherche dans les fiches et la réponse sourcée, derrière le routeur.

    GET  /health                            → le processus répond
    GET  /ready                             → 200 si l'index contient des fiches, 503 sinon
    GET  /recherche?q=...&k=5&rayon=...     → rechercher() : les k fiches les plus proches (contrat du TP 19)
    POST /reponse  {"question", "k"}        → repondre_source() : réponse rédigée, sources citées, contrôles

Les routes appellent les fonctions du module sans rien y ajouter : la logique reste dans
recherche.py et generation.py, utilisables aussi sans serveur (notebooks, ligne de commande).
Les deux fonctions passent par des dépendances FastAPI : les tests les remplacent par des
fausses, sans index ni modèle de langage.

Lancement seul : uvicorn rag.api:app --port 8102     (derrière le routeur : /api/rag/...)
"""

from typing import Annotated, Callable

import openai
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from chat.guardrails import MAX_QUESTION_CHARS

from .generation import K_PAR_DEFAUT, repondre_source
from .recherche import K_MAX, collection_par_defaut, rechercher

app = FastAPI(title="NutriScope — RAG", summary="Recherche sémantique dans les fiches produit et réponse sourcée")

LLM_DOWN = (openai.APIConnectionError, openai.APITimeoutError)


def get_chercher() -> Callable[..., list[dict]]:
    return rechercher


def get_repondre() -> Callable[..., dict]:
    return repondre_source


class Resultat(BaseModel):
    id: str = Field(examples=["fiche:3017620422003"])
    score: float
    texte: str
    metadonnees: dict


class QuestionRAG(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS, examples=["Combien de sucres dans le Nutella ?"])
    k: int = Field(default=K_PAR_DEFAUT, ge=1, le=K_MAX)


class ReponseRAG(BaseModel):
    question: str
    reponse: str
    refus: bool
    fiches_fournies: list[str]
    scores: list[float]
    citations: list[str]
    citations_inconnues: list[str]
    chiffres_non_sources: list[str]
    tokens: dict
    modele: str | None
    latence_s: float


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/ready", responses={503: {"description": "Index vide ou illisible : lancer python -m rag.indexer"}})
def ready() -> JSONResponse:
    try:
        fiches = collection_par_defaut().count()
    except Exception:  # noqa: BLE001  (Chroma absent ou illisible : pas prêt, quelle qu'en soit la raison)
        fiches = 0
    return JSONResponse({"status": "ok" if fiches else "degraded", "fiches": fiches}, status_code=200 if fiches else 503)


# `def` et non `async def` : vectoriser la question et appeler le modèle sont des appels bloquants,
# que FastAPI lance alors dans un thread à part.
@app.get("/recherche", response_model=list[Resultat], summary="Les fiches les plus proches d'une question")
def recherche(
    chercher: Annotated[Callable[..., list[dict]], Depends(get_chercher)],
    q: Annotated[str, Query(min_length=1, max_length=MAX_QUESTION_CHARS, description="La question")],
    k: Annotated[int, Query(ge=1, le=K_MAX, description="Nombre de fiches")] = 5,
    rayon: Annotated[str | None, Query(description="Ne garder qu'un rayon", examples=["Boissons"])] = None,
) -> list[dict]:
    filtres = {"rayon": rayon} if rayon else None
    try:
        return chercher(q, k=k, filtres=filtres)
    except LLM_DOWN:
        raise HTTPException(503, "Le modèle d'embeddings ne répond pas (Ollama est-il démarré ?)") from None


@app.post("/reponse", response_model=ReponseRAG, summary="Réponse rédigée à partir des fiches, sources citées")
def reponse(question: QuestionRAG, repondre: Annotated[Callable[..., dict], Depends(get_repondre)]) -> dict:
    try:
        return repondre(question.question, k=question.k)
    except LLM_DOWN:
        raise HTTPException(503, "Le modèle de langage ne répond pas (Ollama est-il démarré ?)") from None
