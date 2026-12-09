"""
Le cadrage : les documents de la phase 2 (besoin, marché, spécification, pilotage), derrière le routeur
(/api/cadrage/...). Profil "demo" seulement, comme le labo.

    GET /health                                   → le processus répond
    GET /sommaire                                 → les sections, leurs documents et fichiers
    GET /sections/{section}/documents/{document}  → un document, découpé en blocs (texte, image)
    GET /images/{nom}                             → une image des documents
    GET /fichiers/{nom}                           → un fichier à télécharger (tableur, CSV, HTML)

Lancement seul : uvicorn cadrage.app:app --app-dir src/back/cadrage --port 8106
"""

import mimetypes
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse

from .lecture import Cadrage, Introuvable

app = FastAPI(title="NutriScope — cadrage", summary="Le cadrage du projet : besoin, marché, spécification, pilotage")

CADRAGE = Cadrage()


def get_cadrage() -> Cadrage:
    return CADRAGE


CadrageDep = Annotated[Cadrage, Depends(get_cadrage)]


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/sommaire", summary="Les sections du cadrage et leurs documents (menu)")
def sommaire(cadrage: CadrageDep) -> list[dict]:
    return cadrage.sommaire()


@app.get("/sections/{section}/documents/{document}", summary="Un document en blocs", responses={404: {}})
def document(section: str, document: str, cadrage: CadrageDep) -> dict:
    try:
        return cadrage.document(section, document)
    except Introuvable as erreur:
        raise HTTPException(404, str(erreur)) from None


@app.get("/images/{nom}", summary="Une image des documents", response_class=FileResponse, responses={404: {}})
def image(nom: str, cadrage: CadrageDep) -> FileResponse:
    try:
        chemin = cadrage.image(nom)
    except Introuvable as erreur:
        raise HTTPException(404, str(erreur)) from None
    return FileResponse(chemin, media_type=mimetypes.guess_type(chemin.name)[0] or "application/octet-stream")


@app.get("/fichiers/{nom}", summary="Un fichier à télécharger", response_class=FileResponse, responses={404: {}})
def fichier(nom: str, cadrage: CadrageDep) -> FileResponse:
    try:
        chemin = cadrage.fichier(nom)
    except Introuvable as erreur:
        raise HTTPException(404, str(erreur)) from None
    return FileResponse(chemin, filename=chemin.name,
                        media_type=mimetypes.guess_type(chemin.name)[0] or "application/octet-stream")
