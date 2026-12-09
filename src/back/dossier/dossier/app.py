"""
Le dossier : textes officiels, règles de conformité et preuves, derrière le routeur (/api/dossier/...).

    GET  /health                          → le processus répond
    GET  /carte                           → la page de conformité (HTML autonome, affichée par le front)
    GET  /conformite?mode=local|distant   → l'état de chaque règle pour chaque composant
    GET  /regles                          → le référentiel des règles
    GET  /textes/{texte}/articles/{n}     → un article officiel, son explication en clair, les règles qui le citent
    GET  /fiches/{id}                     → une fiche de mesure et ses preuves vérifiées
    GET  /verification                    → la dernière vérification, et si une est en cours
    POST /verification                    → relance la vérification des preuves (si DOSSIER_VERIFICATION=1)
    GET  /projet                          → le plan du projet : chemin critique, planning seul et en équipe

Le service ne fait que lire des fichiers. Relancer la vérification exécute les tests cités : c'est
réservé à la machine de développement (variable DOSSIER_VERIFICATION=1), jamais activé en Docker.

Lancement seul : uvicorn dossier.app:app --app-dir src/back/dossier --port 8105
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from . import chemins, projet
from .conformite import Dossier, charger_rapport

app = FastAPI(title="NutriScope — dossier", summary="Conformité RGPD et AI Act, textes officiels et preuves")


def get_dossier() -> Dossier:
    return Dossier()


DossierDep = Annotated[Dossier, Depends(get_dossier)]


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


def page_html(donnees: dict) -> str:
    """Le gabarit, avec les données dedans. « </ » est échappé : le JSON ne peut pas fermer la balise script."""
    brut = json.dumps(donnees, ensure_ascii=False).replace("</", "<\\/")
    return chemins.GABARIT.read_text(encoding="utf-8").replace("/*__DONNEES__*/null", brut, 1)


@app.get("/carte", summary="La page de conformité", response_class=HTMLResponse)
def carte(dossier: DossierDep) -> HTMLResponse:
    return HTMLResponse(page_html(dossier.page()))


@app.get("/conformite", summary="L'état de chaque règle pour chaque composant")
def conformite(dossier: DossierDep, mode: Literal["local", "distant"] = "local") -> dict:
    noeuds, liens, etats, expositions = dossier.etats(mode)
    return {"mode": mode, "etats": etats, "expositions": expositions}


@app.get("/projet", summary="Le plan du projet : chemin critique et plannings (seul, en équipe)")
def plan_du_projet() -> dict:
    return projet.page()


@app.get("/regles", summary="Le référentiel des règles")
def regles(dossier: DossierDep) -> list[dict]:
    return dossier.regles


@app.get("/textes/{texte}/articles/{numero}", summary="Un article officiel et son explication", responses={404: {}})
def article(texte: str, numero: str, dossier: DossierDep) -> dict:
    try:
        return dossier.article(texte, numero)
    except (KeyError, FileNotFoundError):
        raise HTTPException(404, f"Article inconnu : {texte} {numero}") from None


@app.get("/fiches/{identifiant}", summary="Une fiche de mesure", responses={404: {}})
def fiche(identifiant: str, dossier: DossierDep) -> dict:
    fiches = dossier.page()["fiches"]
    if identifiant not in fiches:
        raise HTTPException(404, f"Fiche inconnue : {identifiant}")
    return fiches[identifiant]


# --- Relancer la vérification -----------------------------------------------------------------

_EN_COURS = threading.Lock()
_DERNIERE_ERREUR: dict = {"texte": None}


def _lancer() -> None:
    try:
        resultat = subprocess.run([sys.executable, "-m", "dossier.verifier"], cwd=chemins.MODULE,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=1800)
        # Code 1 : des preuves en échec, c'est un résultat ; au-delà, la vérification elle-même a planté
        _DERNIERE_ERREUR["texte"] = resultat.stderr[-2000:] if resultat.returncode > 1 else None
    except subprocess.TimeoutExpired:
        _DERNIERE_ERREUR["texte"] = "La vérification a dépassé 30 minutes."
    finally:
        _EN_COURS.release()


@app.get("/verification", summary="La dernière vérification des preuves")
def verification() -> dict:
    rapport = charger_rapport()
    return {
        "en_cours": _EN_COURS.locked(),
        "activee": os.getenv("DOSSIER_VERIFICATION") == "1",
        "derniere": {k: rapport[k] for k in ("date", "commit", "branche", "duree_s")} if rapport else None,
        "erreur": _DERNIERE_ERREUR["texte"],
    }


@app.post("/verification", status_code=202, summary="Relancer la vérification des preuves",
          responses={403: {}, 409: {}})
def relancer() -> dict:
    if os.getenv("DOSSIER_VERIFICATION") != "1":
        raise HTTPException(403, "Relance désactivée ici : elle exécute les tests du projet. "
                                 "Sur la machine de développement, lancer le service avec DOSSIER_VERIFICATION=1, "
                                 "ou lancer python -m dossier.verifier.")
    if not _EN_COURS.acquire(blocking=False):
        raise HTTPException(409, "Une vérification est déjà en cours.")
    threading.Thread(target=_lancer, daemon=True).start()
    return {"en_cours": True}
