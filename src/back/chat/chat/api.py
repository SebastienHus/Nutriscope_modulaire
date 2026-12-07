"""
API web de l'assistant : sert la page de chat et la route qu'elle appelle.

    GET  /          → src/nutriscope/web/index.html
    POST /api/chat  → {"question": "..."}  renvoie  {"reponse": "...", "outils": [...]}

`reponse` est le seul champ lu par la page ; `outils` (appels et résultats) est en plus,
pour vérifier d'où vient chaque chiffre. La page et l'API sont servies par la même origine :
pas de CORS à configurer.

Lancement : python -m nutriscope.assistant   (puis http://localhost:8000)
"""

from contextlib import asynccontextmanager
from pathlib import Path

import openai
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .agent import Assistant
from .catalog import Catalog
from .guardrails import MAX_QUESTION_CHARS

WEB_PAGE = Path(__file__).resolve().parents[1] / "web" / "index.html"

# Créé une seule fois, au démarrage (lifespan), puis partagé par toutes les requêtes :
# recharger le million de produits à chaque question coûterait ~1 s pour rien.
state: dict[str, Assistant] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    state["assistant"] = Assistant(Catalog())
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
