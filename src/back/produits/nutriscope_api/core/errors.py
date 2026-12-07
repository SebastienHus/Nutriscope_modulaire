"""Les erreurs métier et leur traduction en réponses HTTP, en un seul endroit.

Le code métier (``services/``) ne connaît pas HTTP : quand une règle n'est pas respectée, il
lève une exception qui hérite de ``BusinessError``. Un gestionnaire unique la traduit en JSON
avec le bon code de statut. Le format est le même partout : ``{"detail": "...", "code": "..."}``.

Deux autres traductions sont faites ici :
- une base PostgreSQL injoignable (``sqlalchemy.exc.OperationalError``) devient un 503, sans trace
  Python dans la réponse ;
- les erreurs de validation (422) gardent la forme de FastAPI, avec des messages en français.

Exemple ::

    raise NotFoundError("Produit 3017620422003 introuvable")   # → 404 {"detail": ..., "code": "not_found"}
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

log = logging.getLogger("nutriscope_api")


class BusinessError(Exception):
    """Base de toutes les erreurs métier : un message pour l'humain, un code pour la machine."""

    status_code: int = 400
    code: str = "business_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(BusinessError):
    """La ressource demandée n'existe pas (produit inconnu)."""

    status_code = 404
    code = "not_found"


class BusinessRuleError(BusinessError):
    """La demande est bien formée mais n'a pas de sens métier (substituer une boisson alcoolisée)."""

    status_code = 422
    code = "business_rule"


class ServiceUnavailableError(BusinessError):
    """Une dépendance (base, modèle de langage, index) ne répond pas : le client peut réessayer plus tard."""

    status_code = 503
    code = "service_unavailable"


def _handle_business_error(request: Request, error: BusinessError) -> JSONResponse:
    return JSONResponse(status_code=error.status_code, content={"detail": error.message, "code": error.code})


def _handle_database_down(request: Request, error: OperationalError) -> JSONResponse:
    """La base ne répond pas (arrêtée, mauvais mot de passe, délai dépassé) : 503, le détail reste dans les logs."""
    log.error("Base PostgreSQL indisponible : %s", error.orig if error.orig is not None else error)
    return JSONResponse(status_code=503, content={"detail": "Base de données indisponible",
                                                  "code": ServiceUnavailableError.code})


# --- Erreurs de validation (422) : les messages de Pydantic, en français -------------------------
VALIDATION_MESSAGES = {
    "missing": "Champ obligatoire",
    "string_too_short": "Au moins {min_length} caractères",
    "string_too_long": "Au plus {max_length} caractères",
    "string_pattern_mismatch": "Format invalide",
    "too_short": "Au moins {min_length} éléments",
    "too_long": "Au plus {max_length} éléments",
    "greater_than_equal": "Doit être supérieur ou égal à {ge}",
    "less_than_equal": "Doit être inférieur ou égal à {le}",
    "int_parsing": "Doit être un nombre entier",
    "string_type": "Doit être un texte",
    "literal_error": "Valeur inconnue : choisissez parmi {expected}",
    "json_invalid": "JSON mal formé",
    "model_attributes_type": "Doit être un objet JSON",
}


def french_validation_message(error: dict) -> str:
    """La phrase française d'une erreur de validation Pydantic (le message anglais si le type est rare)."""
    error_type = error["type"]
    context = dict(error.get("ctx", {}))
    if error_type in ("string_too_short", "too_short") and context.get("min_length") == 1:
        return "Ne doit pas être vide"
    if error_type == "value_error":
        return error["msg"].removeprefix("Value error, ")
    template = VALIDATION_MESSAGES.get(error_type)
    if template is None:
        return error["msg"]
    if "expected" in context:
        context["expected"] = str(context["expected"]).replace(" or ", " ou ")
    return template.format(**context)


def _handle_validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    details = []
    for item in error.errors():
        translated = dict(item)
        translated["msg"] = french_validation_message(item)
        details.append(translated)
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(details)})


def register_error_handlers(app: FastAPI) -> None:
    """À appeler dans ``create_app``."""
    app.add_exception_handler(BusinessError, _handle_business_error)
    app.add_exception_handler(OperationalError, _handle_database_down)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
