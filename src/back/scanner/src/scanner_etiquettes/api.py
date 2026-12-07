"""
Les routes du scanner : envoyer la photo d'une étiquette, recevoir le contrat.

    GET  /health        → le processus répond
    POST /etiquettes    → fichier image (multipart, champ « image ») → le dictionnaire du contrat

La route ne fait que recevoir le fichier et appeler `scanner_etiquette` : le contrat reste la
seule forme de réponse. Le scanner ne lève jamais d'exception ; une photo illisible, une
fausse image ou un modèle injoignable donnent un 200 avec `statut` et `alertes` remplis.
Seule exception, avant tout appel : un fichier trop lourd est refusé (413).

Lancement seul : uvicorn scanner_etiquettes.api:app --app-dir src --port 8103
(derrière le routeur : /api/scanner/etiquettes). Dépendance en plus : pip install -e "scanner[api]".
"""

from typing import Annotated, Callable

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile

from .workflow import scanner_etiquette

TAILLE_MAX_OCTETS = 10 * 1024 * 1024  # une photo de téléphone pèse 2 à 5 Mo

app = FastAPI(title="NutriScope — scanner d'étiquettes",
              summary="Lire une photo d'étiquette nutritionnelle avec un modèle de vision")


def get_scanner() -> Callable[[bytes], dict]:
    return scanner_etiquette


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


# `def` : l'appel au modèle de vision est bloquant (5 s environ), FastAPI le lance dans un thread à part.
@app.post("/etiquettes", summary="Lire une étiquette", responses={413: {"description": "Fichier de plus de 10 Mo"}})
def lire_etiquette(image: Annotated[UploadFile, File(description="Photo de l'étiquette (JPEG, PNG ou WebP)")],
                   scanner: Annotated[Callable[[bytes], dict], Depends(get_scanner)]) -> dict:
    octets = image.file.read(TAILLE_MAX_OCTETS + 1)
    if len(octets) > TAILLE_MAX_OCTETS:
        raise HTTPException(413, "Image trop lourde : 10 Mo au plus")
    return scanner(octets)
