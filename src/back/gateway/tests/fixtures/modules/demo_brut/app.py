"""
Module d'essai SANS framework : une application ASGI écrite à la main.

Elle montre ce que FastAPI fait à notre place : lire le chemin, choisir la route,
écrire le statut, les en-têtes et le corps. Une application ASGI n'est qu'une
fonction async (scope, receive, send).

Volontairement « non conforme » :
- pas de route de santé ;
- erreurs en texte brut ;
- une redirection vers une adresse sans préfixe (/latest/... → /v2/...).

    GET /v1/substituts/{code}       → ["code", "code"]                 (liste de codes)
    GET /v2/substituts/{code}       → {"code", "substituts": [{...}]}  (objets complets)
    GET /latest/substituts/{code}   → 307 vers /v2/substituts/{code}

Lancement seul : uvicorn modules.demo_brut.app:app --app-dir src --port 8003
"""

import json
import re

SUBSTITUTES = {
    "3017620422003": [
        {"code": "3560070472888", "nom": "Pâte à tartiner noisettes 30 %", "grade": "C"},
        {"code": "3229820129488", "nom": "Purée d'amandes", "grade": "A"},
    ],
    "5449000000996": [
        {"code": "3274080005003", "nom": "Cristaline", "grade": "A"},
    ],
}

ROUTE = re.compile(r"^/(v1|v2|latest)/substituts/(\d+)$")
TEXT = "text/plain; charset=utf-8"


async def respond(send, status: int, body: bytes, content_type: str, headers: list | None = None):
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [(b"content-type", content_type.encode()), *(headers or [])],
    })
    await send({"type": "http.response.body", "body": body})


async def app(scope, receive, send):
    if scope["type"] != "http":  # no lifespan, no websocket: nothing to do
        return
    match = ROUTE.match(scope["path"])
    if match is None:
        return await respond(send, 404, b"introuvable", TEXT)
    if scope["method"] != "GET":
        return await respond(send, 405, b"methode non permise", TEXT)

    version, code = match.groups()
    if version == "latest":
        location = f"/v2/substituts/{code}".encode()
        return await respond(send, 307, b"", TEXT, [(b"location", location)])

    items = SUBSTITUTES.get(code)
    if items is None:
        return await respond(send, 404, f"aucun substitut pour {code}".encode(), TEXT)

    payload = [item["code"] for item in items] if version == "v1" else {"code": code, "substituts": items}
    await respond(send, 200, json.dumps(payload, ensure_ascii=False).encode(), "application/json")
