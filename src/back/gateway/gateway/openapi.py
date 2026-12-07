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
from .registry import ModuleInfo

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}

COMMON_ERROR = {
    "title": "ErreurCommune",
    "type": "object",
    "required": ["detail", "code", "module"],
    "properties": {
        "detail": {"type": "string", "example": "Produit 123 inconnu"},
        "code": {"type": "string", "example": "not_found"},
        "module": {"type": "string", "example": "produits"},
    },
}
ERROR_RESPONSE = {
    "description": "Erreur au format commun (uniformisée par le routeur)",
    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErreurCommune"}}},
}


async def merged_openapi(base: dict, clients: dict[str, ModuleClient],
                         modules: dict[str, ModuleInfo] | None = None, failed: dict[str, str] | None = None) -> dict:
    """base = the router's own OpenAPI; returns it enriched with every module's routes.

    One Swagger tag per service: its summary, origin and TP show next to its routes.
    """
    spec = json.loads(json.dumps(base))  # deep copy
    spec.setdefault("components", {}).setdefault("schemas", {})["ErreurCommune"] = COMMON_ERROR
    modules = modules or {name: client.info for name, client in clients.items()}
    spec["tags"] = [{"name": "routeur", "description": "Supervision et liste des modules (le routeur lui-même)"}]
    spec["tags"] += [{"name": name, "description": _tag_description(info)}
                     for name, info in modules.items() if name in clients]
    unreachable = [f"{name} (n'a pas démarré)" for name in (failed or {})]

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
            unreachable.append(f"{name} (injoignable ou sans description)")
            continue
        paths = _from_openapi(name, module_spec, spec) if module_spec else _from_routes(name, client.info.routes)
        for path, operations in paths.items():
            for method, operation in operations.items():
                if method in HTTP_METHODS:
                    operation["tags"] = [name]
                    operation["operationId"] = f"{name}__{operation.get('operationId', method + path)}"
                    _common_errors(operation)
            spec["paths"][prefix + path] = operations

    _declared_routes(spec, modules)
    description = ["Toutes les routes passent par `/api/<module>/…`. Erreurs : toujours `{detail, code, module}`.",
                   "**(prévue)** : la route répond 501 `not_implemented` tant que le module ne la sert pas. "
                   "**(partielle)** : elle répond, avec l'en-tête `X-Implementation: partial`."]
    not_routed = [f"{name} ({info.kind}, {info.origine or 'origine ?'})"
                  for name, info in modules.items() if info.kind != "service" and not info.planned]
    if not_routed:
        description.append("Modules sans routes : " + ", ".join(not_routed) + ".")
    if unreachable:
        description.append("Modules absents de cette page : " + ", ".join(unreachable) + ".")
    spec["info"]["description"] = "\n\n".join(description)
    return spec


def _declared_routes(spec: dict, modules: dict[str, ModuleInfo]) -> None:
    """Planned routes get a minimal operation answering 501; partial ones get their limit in the summary."""
    tags = {tag["name"] for tag in spec["tags"]}
    for name, info in modules.items():
        for route, note in info.planned.items():
            method, path = route.split(" ", 1)
            operations = spec["paths"].setdefault(f"/api/{name}{path}", {})
            if method.lower() in operations:
                continue  # the module already serves it: its own description wins
            operations[method.lower()] = {
                "tags": [name], "summary": f"(prévue) {note}", "operationId": f"{name}__planned_{method}{path}",
                "parameters": [{"name": p, "in": "path", "required": True, "schema": {"type": "string"}}
                               for p in re.findall(r"{(\w+)}", path)],
                "responses": {"501": ERROR_RESPONSE},
            }
            if name not in tags:
                spec["tags"].append({"name": name, "description": _tag_description(info)})
                tags.add(name)
        for route, note in info.partial.items():
            method, path = route.split(" ", 1)
            operation = spec["paths"].get(f"/api/{name}{path}", {}).get(method.lower())
            if operation is not None:
                operation["summary"] = f"(partielle) {operation.get('summary', '')} · manque : {note}"


def _tag_description(info: ModuleInfo) -> str:
    tp = ", ".join(str(number) for number in info.tp)
    parts = [info.summary, f"origine : **{info.origine or '?'}**", f"TP {tp}" if tp else ""]
    return " · ".join(part for part in parts if part)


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
