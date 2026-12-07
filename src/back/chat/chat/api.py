"""
API web de l'assistant : sert la page de chat et la route qu'elle appelle.

    GET  /                → chat/web/index.html
    POST /api/chat        → {"question": "..."}  renvoie  {"reponse": "...", "outils": [...]}
    GET  /api/produits?q= → {"total", "produits": [fiches]} : nom ou code-barres, sans modèle de langage

`reponse` est le seul champ lu par la page ; `outils` (appels et résultats) est en plus,
pour vérifier d'où vient chaque chiffre. La page et l'API sont servies par la même origine :
pas de CORS à configurer.

Lancement : python -m chat   (puis http://localhost:8000)
"""

import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import openai
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .agent import Assistant
from .catalog import Catalog
from .guardrails import MAX_QUESTION_CHARS

WEB_PAGE = Path(__file__).resolve().parent / "web" / "index.html"

# Créé une seule fois, au démarrage (lifespan), puis partagé par toutes les requêtes :
# recharger le million de produits à chaque question coûterait ~1 s pour rien.
state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    state["catalog"] = Catalog()
    state["assistant"] = Assistant(state["catalog"])
    yield
    state.clear()


app = FastAPI(title="NutriScope — assistant", lifespan=lifespan)


class ChatRequest(BaseModel):
    # Pydantic refuse (erreur 422) une question vide ou trop longue avant même notre code
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)


class ChatResponse(BaseModel):
    reponse: str
    outils: list[dict] = []


@app.get("/", include_in_schema=False)
def page() -> FileResponse:
    return FileResponse(WEB_PAGE)


# `def` et non `async def` : l'appel au modèle est bloquant, FastAPI le lance alors dans un
# thread à part et peut servir d'autres requêtes pendant ce temps.
@app.post("/api/chat")
def chat(request: ChatRequest) -> ChatResponse:
    try:
        answer = state["assistant"].ask(request.question)
    except (openai.APIConnectionError, openai.APITimeoutError):
        # Ollama arrêté ou trop lent : 503 = « service indisponible », la page l'affiche
        raise HTTPException(503, "Le modèle de langage ne répond pas (Ollama est-il démarré ?)") from None
    outils = [{"outil": call.name, "arguments": call.arguments, "resultat": call.result}
              for call in answer.appels]
    return ChatResponse(reponse=answer.reponse, outils=outils)


# Recherche directe dans le même catalogue que l'assistant, SANS modèle de langage :
# le front trouve un produit par nom ou code-barres même quand Ollama est arrêté.
@app.get("/api/produits")
def produits(q: Annotated[str, Query(min_length=2, max_length=MAX_QUESTION_CHARS, description="Nom ou code-barres")],
             limit: Annotated[int, Query(ge=1, le=50)] = 10) -> dict:
    code = q.strip() if re.fullmatch(r"\d{8,14}", q.strip()) else None
    total, fiches = state["catalog"].search(name=None if code else q, code=code, limit=limit)
    return {"total": total, "produits": fiches}
