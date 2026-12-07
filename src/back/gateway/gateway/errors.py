"""
Le cœur du routeur : ramener TOUTE réponse d'erreur à une seule forme,

    {"detail": "Produit 123 inconnu", "code": "not_found", "module": "demo_fastapi"}

quel que soit ce que le module a renvoyé :

    FastAPI   {"detail": "..."}  ou  {"detail": [{"loc": [...], "msg": "..."}]} (422)
    Flask     page HTML : <title>404 Not Found</title> ... <p>description</p>
    maison    {"error": "..."}, {"message": "..."} ou du texte brut

Le statut HTTP reste celui du module : une 404 reste une 404.
"""

import json
import re
from http import HTTPStatus

CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    422: "validation_error",
    429: "too_many_requests",
    500: "internal_error",
    501: "not_implemented",
    502: "bad_gateway",
    503: "unavailable",
    504: "timeout",
}


def error_body(status: int, detail: str, module: str) -> dict:
    return {"detail": detail, "code": CODES.get(status, "error"), "module": module}


def extract_detail(status: int, content_type: str, body: bytes) -> str:
    """Finds the human message inside whatever the module sent back."""
    text = body.decode("utf-8", errors="replace").strip()
    detail = ""
    if "json" in content_type:
        detail = _from_json(text)
    elif "html" in content_type:
        detail = _from_html(text)
    elif text:
        detail = text[:300]
    return detail or _phrase(status)


def _from_json(text: str) -> str:
    try:
        data = json.loads(text)
    except ValueError:
        return ""
    if isinstance(data, dict):
        for key in ("detail", "error", "message"):
            if key in data:
                return _flatten(data[key])
    return ""


def _flatten(value) -> str:
    """FastAPI's 422 gives a list of errors: turn it into one readable line."""
    if isinstance(value, str):
        return value
    if isinstance(value, list) and all(isinstance(item, dict) and "msg" in item for item in value):
        parts = []
        for item in value:
            location = item.get("loc", [])[1:]  # drop "path" / "query" / "body"
            field = ".".join(str(part) for part in location)
            parts.append(f"{field}: {item['msg']}" if field else item["msg"])
        return "; ".join(parts)
    return json.dumps(value, ensure_ascii=False)


def _from_html(text: str) -> str:
    # <p> holds Flask's description (abort(404, description=...)); <title> is the fallback.
    for tag in ("p", "title"):
        match = re.search(rf"<{tag}>(.*?)</{tag}>", text, re.S | re.I)
        if match:
            return re.sub(r"<[^>]+>", "", match.group(1)).strip()
    return ""


def _phrase(status: int) -> str:
    try:
        return HTTPStatus(status).phrase
    except ValueError:
        return "Erreur"
