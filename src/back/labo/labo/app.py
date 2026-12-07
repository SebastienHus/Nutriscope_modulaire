"""
Le labo : la vitrine des notebooks, derrière le routeur (/api/labo/...). Profil "demo" seulement.

    GET /health                                 → le processus répond
    GET /chapitres                              → le menu : chapitres et étapes, avec `disponible`
    GET /chapitres/{chapitre}/etapes/{etape}    → la synthèse normalisée d'une étape (labo.lecture)
    GET /figures/{chapitre}/{n}                 → le PNG numéro n du chapitre

Aucune dépendance lourde : le labo lit des fichiers, il ne peut pas faire tomber le produit.

Lancement seul : uvicorn labo.app:app --app-dir src/back/labo --port 8104
"""

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse

from .lecture import Introuvable, Labo

app = FastAPI(title="NutriScope — labo", summary="Ce que les notebooks ont trouvé, lisible par un néophyte")

LABO = Labo()


def get_labo() -> Labo:
    return LABO


LaboDep = Annotated[Labo, Depends(get_labo)]


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/chapitres", summary="Les chapitres et leurs étapes (menu)")
def chapitres(labo: LaboDep) -> list[dict]:
    return labo.chapitres()


@app.get("/chapitres/{chapitre}/etapes/{etape}", summary="La synthèse d'une étape", responses={404: {}})
def etape(chapitre: str, etape: str, labo: LaboDep) -> dict:
    try:
        return labo.etape(chapitre, etape)
    except Introuvable as erreur:
        raise HTTPException(404, str(erreur)) from None


@app.get("/figures/{chapitre}/{n}", summary="Une figure du chapitre (PNG)", response_class=FileResponse,
         responses={404: {}})
def figure(chapitre: str, n: int, labo: LaboDep) -> FileResponse:
    try:
        return FileResponse(labo.figure(chapitre, n), media_type="image/png")
    except Introuvable as erreur:
        raise HTTPException(404, str(erreur)) from None
