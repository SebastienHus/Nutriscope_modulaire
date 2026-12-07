"""
Un seul Swagger pour tous les modules.

Le Swagger d'un module, ouvert à travers le routeur, ne marche pas : sa page charge
"/openapi.json" écrit en dur (une adresse dans le contenu, que le routeur ne corrige pas).
Le routeur construit donc SA description, avec les routes de tous les modules :

- module qui publie un OpenAPI (FastAPI) : on le récupère et on préfixe ses chemins ;
- module sans OpenAPI (Flask, sans framework) : on part des routes du manifeste
  (écrites par le recensement, ou à la main) → description minimale ;
- les erreurs sont décrites au format commun : c'est ce que le routeur renvoie vraiment.
"""

import json
import re

import httpx

from .client import ModuleClient

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}

COMMON_ERROR = {
    "title": "ErreurCommune",
    "type": "object",
    "required": ["detail", "code", "module"],
    "properties": {
        "detail": {"type": "string", "example": "Produit 123 inconnu"},
        "code": {"type": "string", "example": "not_found"},
        "module": {"type": "string", "example": "demo_fastapi"},
    },
}
ERROR_RESPONSE = {
    "description": "Erreur au format commun (uniformisée par le routeur)",
    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErreurCommune"}}},
}


async def merged_openapi(base: dict, clients: dict[str, ModuleClient]) -> dict:
    """base = the router's own OpenAPI; returns it enriched with every module's routes."""
    spec = json.loads(json.dumps(base))  # deep copy
    spec.setdefault("components", {}).setdefault("schemas", {})["ErreurCommune"] = COMMON_ERROR
    unreachable = []

    for name, client in clients.items():
        prefix = f"/api/{name}"
        module_spec = None
        if client.info.openapi:
            try:
                reply = await client.request("GET", client.info.openapi)
                if reply.status_code == 200:
                    module_spec = reply.json()
            except (httpx.TransportError, ValueError):
                pass
        if module_spec is None and not client.info.routes:
            unreachable.append(name)
            continue
        paths = _from_openapi(name, module_spec, spec) if module_spec else _from_routes(name, client.info.routes)
        for path, operations in paths.items():
            for method, operation in operations.items():
                if method in HTTP_METHODS:
                    operation["tags"] = [name]
                    operation["operationId"] = f"{name}__{operation.get('operationId', method + path)}"
                    _common_errors(operation)
            spec["paths"][prefix + path] = operations

    if unreachable:
        spec["info"]["description"] = "Modules absents de cette page (injoignables ou sans description) : " + ", ".join(unreachable)
    return spec


def _from_openapi(name: str, module_spec: dict, spec: dict) -> dict:
    # Schemas get the module name as prefix: two modules may both define "Produit".
    text = json.dumps(module_spec).replace('"#/components/schemas/', f'"#/components/schemas/{name}__')
    module_spec = json.loads(text)
    for schema_name, schema in module_spec.get("components", {}).get("schemas", {}).items():
        spec["components"]["schemas"][f"{name}__{schema_name}"] = schema
    return module_spec.get("paths", {})


def _from_routes(name: str, routes: tuple[str, ...]) -> dict:
    """'GET /v1/scores/{code}' → a minimal OpenAPI operation, enough for Swagger's "Try it out"."""
    paths: dict[str, dict] = {}
    for route in routes:
        method, path = route.split(" ", 1)
        parameters = [{"name": p, "in": "path", "required": True, "schema": {"type": "string"}}
                      for p in re.findall(r"{(\w+)}", path)]
        paths.setdefault(path, {})[method.lower()] = {
            "summary": route,
            "description": f"Décrite depuis le manifeste de {name} : ce module ne publie pas d'OpenAPI.",
            "parameters": parameters,
            "responses": {"200": {"description": "Réponse du module (forme non décrite)"}},
        }
    return paths


def _common_errors(operation: dict) -> None:
    responses = operation.setdefault("responses", {})
    for code in list(responses):
        if code[0] in "45":
            responses[code] = ERROR_RESPONSE
    responses.setdefault("4XX", ERROR_RESPONSE)
    responses.setdefault("5XX", ERROR_RESPONSE)
