"""
Script de recensement : passe les modules au crible.

Pour chaque dossier de src/modules/ :
1. charge l'application (entrypoint du manifeste, sinon <dossier>.app:app) ;
2. détecte son framework (objet FastAPI/Starlette, objet Flask, ou simple fonction ASGI/WSGI) ;
3. liste ses vraies routes (app.routes, app.url_map) quand un framework permet de les lire ;
4. sonde sa santé (/health, /healthz, /sante, /status) et la forme de ses erreurs (JSON, HTML, texte) ;
5. écrit ou complète son module.toml et génère docs/routes.md.

Il n'écrit dans les modules QUE leur description (module.toml), jamais de code.
url et entrypoint écrits à la main sont conservés.

Lancement : python -m gateway.scan      (avec src/ dans le chemin, voir README)
"""

import asyncio
import inspect
import re
import tomllib
from contextlib import AsyncExitStack
from pathlib import Path

from .client import ModuleClient, enter_lifespan
from .registry import MODULES_DIR, ModuleInfo, load_app

ROOT = MODULES_DIR.parents[1]
HEALTH_CANDIDATES = ("/health", "/healthz", "/sante", "/status")
UNKNOWN_PATH = "/__route_inconnue_du_recensement__"


def detect(app) -> tuple[str, str, list[tuple[str, str]] | None]:
    """Returns (framework, interface, routes). routes is None when no framework can list them."""
    try:
        from starlette.applications import Starlette
    except ImportError:
        Starlette = None
    try:
        from flask import Flask
    except ImportError:
        Flask = None

    if Starlette is not None and isinstance(app, Starlette):
        if hasattr(app, "openapi"):
            # FastAPI: read its public OpenAPI contract rather than app.routes, whose internal
            # objects change between versions (FastAPI 0.165 nests included routers).
            paths = app.openapi().get("paths", {})
            routes = [(",".join(sorted(m.upper() for m in ops)), path) for path, ops in paths.items()]
            return "fastapi", "asgi", routes
        routes = [(",".join(sorted(getattr(r, "methods", None) or ["*"])), r.path)
                  for r in app.routes if hasattr(r, "path")]
        return "starlette", "asgi", routes

    if Flask is not None and isinstance(app, Flask):
        # Flask writes parameters <code> or <int:code>; OpenAPI writes {code}.
        routes = [(",".join(sorted(rule.methods - {"HEAD", "OPTIONS"})),
                   re.sub(r"<(?:[^:<>]+:)?([^<>]+)>", r"{\1}", rule.rule))
                  for rule in app.url_map.iter_rules() if rule.endpoint != "static"]
        return "flask", "wsgi", routes

    # No framework: an ASGI app is an async callable, a WSGI app a plain one.
    target = app if inspect.isfunction(app) else getattr(app, "__call__", app)
    if inspect.iscoroutinefunction(target):
        return "asgi", "asgi", None
    return "wsgi", "wsgi", None


async def probe(info: ModuleInfo) -> tuple[str, str]:
    """Calls the module exactly like the router does (local mode). Returns (health, native_errors)."""
    client = ModuleClient(info, "local")
    try:
        async with AsyncExitStack() as stack:
            await enter_lifespan(client.app, stack)
            health = ""
            for path in HEALTH_CANDIDATES:
                if (await client.request("GET", path)).status_code == 200:
                    health = path
                    break
            content_type = (await client.request("GET", UNKNOWN_PATH)).headers.get("content-type", "")
    finally:
        await client.aclose()
    errors = "json" if "json" in content_type else "html" if "html" in content_type else "texte"
    return health, errors


def scan_module(folder: Path) -> tuple[dict, list | None]:
    """Detected manifest values for one module folder (nothing written)."""
    manifest_path = folder / "module.toml"
    existing = {}
    if manifest_path.exists():
        existing = tomllib.loads(manifest_path.read_text(encoding="utf-8")).get("module", {})

    name = folder.name
    entrypoint = existing.get("entrypoint", f"modules.{name}.app:app")
    app = load_app(entrypoint)
    framework, interface, routes = detect(app)
    info = ModuleInfo(name=name, framework=framework, interface=interface, entrypoint=entrypoint)
    health, errors = asyncio.run(probe(info))
    openapi = (getattr(app, "openapi_url", None) or "") if framework == "fastapi" else ""

    if routes is None and existing.get("routes"):
        # No framework to read routes from: keep the ones written by hand in the manifest.
        routes = [tuple(route.split(" ", 1)) for route in existing["routes"]]

    values = {
        "name": name,
        "framework": framework,
        "interface": interface,
        "entrypoint": entrypoint,
        "url": existing.get("url", f"http://{name}:8000"),
        # a health route written by hand wins if detection found none
        "health": health or existing.get("health", ""),
        "native_errors": errors,  # informative: what the router has to normalize
        "openapi": openapi,
    }
    if not openapi and routes:
        # No OpenAPI published: the router describes the module in Swagger from this list.
        values["routes"] = [f"{method.split(',')[0]} {path}" for method, path in routes]
    return values, routes


def write_manifest(folder: Path, values: dict) -> None:
    lines = ["# Généré par gateway.scan — url, entrypoint, health et routes peuvent être corrigés à la main.",
             "[module]"]
    for key, value in values.items():
        if isinstance(value, list):
            lines.append(f"{key} = [")
            lines += [f'    "{item}",' for item in value]
            lines.append("]")
        else:
            lines.append(f'{key} = "{value}"')
    (folder / "module.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def routes_markdown(results: list[tuple[dict, list | None]]) -> str:
    out = ["# Routes recensées", "", "Généré par `python -m gateway.scan`. Ne pas modifier à la main.", ""]
    for values, routes in results:
        name = values["name"]
        health = values["health"] or "aucune (vivant s'il répond)"
        out += [f"## {name}", "",
                f"Framework : {values['framework']} · santé : {health} · erreurs natives : {values['native_errors']}", ""]
        if routes is None:
            out += ["Routes non listables : pas de framework, voir le code du module.", ""]
            continue
        out += ["| Méthodes | Chemin dans le module | Adresse via le routeur |", "|---|---|---|"]
        out += [f"| {methods} | `{path}` | `/api/{name}{path}` |" for methods, path in routes]
        out.append("")
    return "\n".join(out)


def find_module_folders() -> list[Path]:
    return sorted(p for p in MODULES_DIR.iterdir() if p.is_dir() and (p / "__init__.py").exists())


def main() -> None:
    results = []
    for folder in find_module_folders():
        values, routes = scan_module(folder)
        write_manifest(folder, values)
        results.append((values, routes))
        print(f"{values['name']:<14} {values['framework']:<9} santé={values['health'] or '-':<8} "
              f"erreurs={values['native_errors']:<6} routes={'?' if routes is None else len(routes)}")
    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)
    (docs / "routes.md").write_text(routes_markdown(results), encoding="utf-8")
    print(f"→ {docs / 'routes.md'}")


if __name__ == "__main__":
    main()
