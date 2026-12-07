"""
Module d'essai écrit avec FastAPI.

Volontairement « non conforme », comme l'assistant NutriScope :
- ses routes portent déjà leur propre préfixe (/api/v1/...) ;
- il a besoin de son lifespan : le catalogue est chargé au démarrage ;
- ses erreurs sont au format FastAPI : {"detail": "..."}, ou une liste pour la 422.

    GET /api/v1/produits/{code}   → {"code", "nom", "nutriscore": "E"}
    GET /api/v2/produits/{code}   → {"code", "produit": {...}, "nutriscore": {"grade", "score"}}
    GET /health

Lancement seul : uvicorn modules.demo_fastapi.app:app --app-dir src --port 8001
"""

from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, FastAPI, HTTPException, Path, Request

CATALOGUE = {
    "3017620422003": {"nom": "Nutella", "marque": "Ferrero", "grade": "E", "score": 26},
    "5449000000996": {"nom": "Coca-Cola", "marque": "Coca-Cola", "grade": "E", "score": 19},
    "3274080005003": {"nom": "Cristaline", "marque": "Cristaline", "grade": "A", "score": -1},
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Stands for a slow loading step (database, model…): if nobody runs the lifespan,
    # app.state.catalogue does not exist and every route answers 500.
    app.state.catalogue = dict(CATALOGUE)
    yield
    app.state.catalogue.clear()


app = FastAPI(title="demo_fastapi", lifespan=lifespan)

# A barcode: 8 to 14 digits. Anything else → 422 raised by FastAPI itself.
Code = Annotated[str, Path(pattern=r"^\d{8,14}$")]


def find_product(request: Request, code: str) -> dict:
    product = request.app.state.catalogue.get(code)
    if product is None:
        raise HTTPException(404, f"Produit {code} inconnu")
    return product


v1 = APIRouter(prefix="/api/v1", tags=["v1"])
v2 = APIRouter(prefix="/api/v2", tags=["v2"])


@v1.get("/produits/{code}")
def product_v1(code: Code, request: Request) -> dict:
    product = find_product(request, code)
    return {"code": code, "nom": product["nom"], "nutriscore": product["grade"]}


@v2.get("/produits/{code}")
def product_v2(code: Code, request: Request) -> dict:
    # v2 changes the shape: nested objects instead of flat fields.
    product = find_product(request, code)
    return {
        "code": code,
        "produit": {"nom": product["nom"], "marque": product["marque"]},
        "nutriscore": {"grade": product["grade"], "score": product["score"]},
    }


app.include_router(v1)
app.include_router(v2)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
