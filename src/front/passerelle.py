"""
Le seul fichier du front qui parle HTTP, et il ne parle qu'au routeur.

Règle d'architecture du TP 24 : l'appli ne connaît ni la base, ni les modèles, ni l'adresse
des modules. Elle connaît UNE adresse, `GATEWAY_URL`, et le chemin `/api/<module>/<route>`.

Chaque appel rend un objet `Reponse`, jamais une exception : les pages décident de l'écran
d'après le statut (voir docs/contrat-front.md, « Quel écran afficher ») :
- 501, code `not_implemented`         → écran « pas encore implémenté » ;
- 2xx + en-tête `X-Implementation: partial` → la page, avec un bandeau ;
- autre erreur                         → écran d'erreur qui affiche `detail`.

Adresse du routeur, dans l'ordre : variable d'environnement `GATEWAY_URL`, puis
http://127.0.0.1:8100 (développement). Sous Docker : http://gateway:8000.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any

import httpx
import streamlit as st

GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://127.0.0.1:8100").rstrip("/")
# Le modèle de langage peut prendre plusieurs dizaines de secondes sur processeur
DELAI_S = 120


@dataclass
class Reponse:
    statut: int                       # 0 : le routeur n'a pas répondu du tout
    donnees: Any = None               # le JSON (ou les octets d'une image) si tout va bien
    code: str | None = None           # code d'erreur commun : not_found, unavailable, not_implemented…
    detail: str | None = None         # phrase en français, affichable telle quelle
    module: str | None = None         # en-tête X-Module : qui a répondu
    latence_ms: float | None = None   # en-tête X-Process-Time-Ms, mesuré par le routeur
    partiel: str | None = None        # ce qui manque, si X-Implementation: partial
    entetes: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return 200 <= self.statut < 300

    @property
    def pas_encore(self) -> bool:
        return self.statut == 501 or self.code == "not_implemented"


def appeler(methode: str, chemin: str, **kwargs) -> Reponse:
    """Envoie une requête au routeur et rend une `Reponse`, quoi qu'il arrive."""
    try:
        # trust_env=False : un proxy déclaré dans l'environnement ne doit pas intercepter une adresse locale
        with httpx.Client(timeout=DELAI_S, trust_env=False) as client:
            r = client.request(methode, GATEWAY_URL + chemin, **kwargs)
    except httpx.TimeoutException:
        return Reponse(0, code="timeout", detail=f"Pas de réponse au bout de {DELAI_S} s.")
    except httpx.TransportError:
        return Reponse(0, code="unreachable", detail=f"Le serveur NutriScope ne répond pas ({GATEWAY_URL}).")

    module = r.headers.get("x-module")
    latence = r.headers.get("x-process-time-ms")
    reponse = Reponse(r.status_code, module=module, entetes=dict(r.headers),
                      latence_ms=float(latence) if latence else None)

    if r.status_code >= 400:
        try:
            erreur = r.json()
        except ValueError:
            erreur = {}
        # FastAPI rend parfois une liste dans `detail` (erreur de validation 422) : on la résume
        detail = erreur.get("detail") if isinstance(erreur, dict) else None
        if isinstance(detail, list):
            detail = "; ".join(str(e.get("msg", e)) for e in detail)
        reponse.code = erreur.get("code") if isinstance(erreur, dict) else None
        reponse.detail = detail or f"Erreur {r.status_code}"
        reponse.module = (erreur.get("module") if isinstance(erreur, dict) else None) or module
        return reponse

    reponse.donnees = r.json() if "json" in r.headers.get("content-type", "") else r.content
    if r.headers.get("x-implementation") == "partial":
        reponse.partiel = ce_qui_manque(module, methode, chemin)
    return reponse


def ce_qui_manque(module: str | None, methode: str, chemin: str) -> str:
    """Le texte de `GET /api/modules` → <module>.partial[route] qui correspond à cette requête.

    Les routes y sont écrites en gabarit (`GET /api/v1/products/{code}/score`) : on remplace
    chaque `{…}` par « un segment quelconque » pour comparer avec le chemin réel.
    """
    partiels = (modules().get(module) or {}).get("partial") or {}
    chemin_module = chemin.split("?")[0].removeprefix(f"/api/{module}")
    for route, note in partiels.items():
        verbe, _, gabarit = route.partition(" ")
        motif = "^" + re.sub(r"\\\{[^/]+?\\\}", "[^/]+", re.escape(gabarit)) + "$"
        if verbe.upper() == methode.upper() and re.match(motif, chemin_module):
            return note
    return "Certaines parties de cette fonctionnalité ne sont pas encore faites."


# --- Les lectures qui ne changent pas pendant une démo : en cache --------------------------
# On met en cache le dictionnaire, pas l'exception : une panne est mémorisée elle aussi,
# sinon un routeur absent serait réinterrogé (et attendu) à chaque clic.

@st.cache_data(ttl=300, show_spinner=False)
def modules() -> dict:
    """`GET /api/modules` : de quoi construire le menu sans aucune liste en dur."""
    r = appeler("GET", "/api/modules")
    return r.donnees if r.ok else {}


@st.cache_data(ttl=30, show_spinner=False)
def sante() -> dict:
    """`GET /api/health` : {"status": "ok" | "degraded", "modules": {nom: "ok" | "down"}}, ou {} si injoignable."""
    r = appeler("GET", "/api/health")
    return r.donnees if r.ok else {}


@st.cache_data(ttl=300, show_spinner=False)
def labo_chapitres() -> list:
    r = appeler("GET", "/api/labo/chapitres")
    return r.donnees if r.ok else []


@st.cache_data(ttl=300, show_spinner=False)
def labo_etape(chapitre: str, etape: str) -> Reponse:
    return appeler("GET", f"/api/labo/chapitres/{chapitre}/etapes/{etape}")


@st.cache_data(ttl=300, show_spinner=False)
def labo_figure(chapitre: str, n: int) -> bytes | None:
    r = appeler("GET", f"/api/labo/figures/{chapitre}/{n}")
    return r.donnees if r.ok else None


@st.cache_data(ttl=300, show_spinner=False)
def cadrage_sommaire() -> list:
    r = appeler("GET", "/api/cadrage/sommaire")
    return r.donnees if r.ok else []


@st.cache_data(ttl=300, show_spinner=False)
def cadrage_document(section: str, document: str) -> Reponse:
    return appeler("GET", f"/api/cadrage/sections/{section}/documents/{document}")


@st.cache_data(ttl=300, show_spinner=False)
def cadrage_image(nom: str) -> bytes | None:
    r = appeler("GET", f"/api/cadrage/images/{nom}")
    return r.donnees if r.ok else None


@st.cache_data(ttl=300, show_spinner=False)
def cadrage_fichier(nom: str) -> bytes | None:
    r = appeler("GET", f"/api/cadrage/fichiers/{nom}")
    return r.donnees if r.ok else None
