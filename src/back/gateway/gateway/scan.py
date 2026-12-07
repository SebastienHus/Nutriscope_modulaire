"""
Script de recensement : passe les modules au crible.

Pour chaque dossier src/back/<module>/ qui a un module.toml :
1. lit ce qui est écrit à la main (nom, origine, type, TP, chemins, entrypoint…), qu'il ne touche jamais ;
2. pour un service : charge l'application, détecte son framework, liste ses vraies routes
   (app.openapi(), app.url_map) et sonde sa santé et la forme de ses erreurs ;
3. réécrit le module.toml (champs détectés complétés) ;
4. génère docs/routes.md (les routes de chaque service) et docs/modules.md
   (chaque module, son origine et ce qui reste à refaire).

Il n'écrit dans les modules QUE leur description (module.toml), jamais de code.
Un service qui ne se charge pas (dépendance absente…) garde son manifeste tel quel.

Lancement : python -m gateway.scan      (depuis src/back/gateway, ou avec ce dossier dans le chemin)
"""

import asyncio
import inspect
import json
import re
import tomllib
from contextlib import AsyncExitStack
from pathlib import Path

from .client import ModuleClient, enter_lifespan
from .registry import MODULES_DIR, ModuleInfo, add_module_paths, load_app, read_manifest, read_manifests

ROOT = MODULES_DIR.parents[1]
HEALTH_CANDIDATES = ("/health", "/health/live", "/healthz", "/sante", "/status")
UNKNOWN_PATH = "/__route_inconnue_du_recensement__"
# Order of the keys in a written manifest: what is written by hand first, then what is detected.
KEYS = ("name", "summary", "origine", "kind", "profil", "tp", "depends_on", "pythonpath", "entrypoint", "factory",
        "framework", "interface", "url", "health", "ready", "native_errors", "openapi", "timeout", "routes")
TO_REDO = {"collectif": "oui", "mixte": "en partie", "perso": "non"}
HEADER = "# Complété par gateway.scan : les champs et commentaires écrits à la main sont conservés."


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
    """Manifest values for one module folder, detected ones included (nothing written)."""
    existing = tomllib.loads((folder / "module.toml").read_text(encoding="utf-8")).get("module", {})
    values = {"name": folder.name, **existing}
    if values.get("kind", "service") != "service":
        return values, None

    values.setdefault("entrypoint", "app:app")
    app = load_app(values["entrypoint"], values.get("factory", False))
    framework, interface, routes = detect(app)
    info = ModuleInfo(name=values["name"], framework=framework, interface=interface,
                      entrypoint=values["entrypoint"], factory=values.get("factory", False))
    health, errors = asyncio.run(probe(info))
    openapi = (getattr(app, "openapi_url", None) or "") if framework == "fastapi" else ""

    if routes is None and existing.get("routes"):
        # No framework to read routes from: keep the ones written by hand in the manifest.
        routes = [tuple(route.split(" ", 1)) for route in existing["routes"]]

    values.update({
        "framework": framework,
        "interface": interface,
        "url": existing.get("url", f"http://{values['name']}:8000"),
        # a health route written by hand wins over detection
        "health": existing.get("health") or health,
        "native_errors": errors,  # informative: what the router has to normalize
        "openapi": openapi,
    })
    values.pop("routes", None)
    if not openapi and routes:
        # No OpenAPI published: the router describes the module in Swagger from this list.
        values["routes"] = [f"{method.split(',')[0]} {path}" for method, path in routes]
    return values, routes


def toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        inline = "[" + ", ".join(toml_value(item) for item in value) + "]"
        if len(inline) <= 60:
            return inline
        return "[\n" + "".join(f"    {toml_value(item)},\n" for item in value) + "]"
    return json.dumps(value, ensure_ascii=False)  # a JSON string is a valid TOML basic string


def write_manifest(folder: Path, values: dict) -> None:
    path = folder / "module.toml"
    comments = hand_comments(path.read_text(encoding="utf-8")) if path.exists() else {}
    lines = [HEADER, *comments.get("", []), "[module]"]
    ordered = [key for key in KEYS if key in values] + [key for key in values if key not in KEYS]
    tables = [key for key in ordered if isinstance(values[key], dict)]  # planned, partial: [module.<key>]
    for key in ordered:
        if key not in tables:
            lines += comments.get(key, [])
            lines.append(f"{key} = {toml_value(values[key])}")
    for key in tables:
        lines += ["", *comments.get(key, []), f"[module.{key}]"]
        lines += [f"{toml_value(route)} = {toml_value(note)}" for route, note in values[key].items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def hand_comments(text: str) -> dict[str, list[str]]:
    """Comments written by hand, attached to the key that follows them ("" = before [module])."""
    comments: dict[str, list[str]] = {}
    pending: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            if stripped != HEADER:
                pending.append(stripped)
        elif stripped == "[module]":
            comments[""], pending = pending, []
        elif match := re.fullmatch(r"\[module\.(\w+)\]", stripped):
            if pending:
                comments[match.group(1)], pending = pending, []
        elif match := re.match(r"(\w+)\s*=", stripped):
            if pending:
                comments[match.group(1)], pending = pending, []
    return comments


def routes_markdown(results: list[tuple[dict, list | None]]) -> str:
    out = ["# Routes recensées", "", "Généré par `python -m gateway.scan`. Ne pas modifier à la main.", ""]
    for values, routes in results:
        if values.get("kind", "service") != "service":
            continue
        name = values["name"]
        health = values.get("health") or "aucune (vivant s'il répond)"
        out += [f"## {name}", "",
                f"Framework : {values.get('framework', '?')} · santé : {health} · "
                f"erreurs natives : {values.get('native_errors', '?')}", ""]
        if routes is None:
            out += ["Routes non listées : module non chargé au recensement, ou sans framework.", ""]
            continue
        out += ["| Méthodes | Chemin dans le module | Adresse via le routeur |", "|---|---|---|"]
        out += [f"| {methods} | `{path}` | `/api/{name}{path}` |" for methods, path in routes]
        out.append("")
    return "\n".join(out)


def modules_markdown(registry: dict[str, ModuleInfo]) -> str:
    """One table, sorted by origin: the collective modules (to redo one day) come first."""
    order = {origin: rank for rank, origin in enumerate(TO_REDO)}
    infos = sorted(registry.values(), key=lambda info: (order.get(info.origine, -1), info.name))
    out = ["# Modules", "",
           "Généré par `python -m gateway.scan` à partir des `module.toml`. Ne pas modifier à la main.", "",
           "« À refaire » : un module **collectif** est le travail de l'équipe, repris tel quel ;",
           "je le referai moi-même à terme. Un module **mixte** contient les deux.", "",
           "| Module | Origine | À refaire | Type | TP | Rôle | Dépend de |", "|---|---|---|---|---|---|---|"]
    for info in infos:
        tp = ", ".join(str(number) for number in info.tp)
        depends = ", ".join(info.depends_on) or "-"
        out.append(f"| `{info.name}` | {info.origine or '?'} | {TO_REDO.get(info.origine, '?')} | {info.kind} "
                   f"| {tp} | {info.summary} | {depends} |")
    return "\n".join(out) + "\n"


def main(modules_dir: Path = MODULES_DIR, docs_dir: Path = ROOT / "docs") -> None:
    add_module_paths(read_manifests(modules_dir, profiles={"*"}))
    results = []
    for manifest in sorted(modules_dir.glob("*/module.toml")):
        folder = manifest.parent
        try:
            values, routes = scan_module(folder)
        except Exception as error:  # noqa: BLE001  (one broken module must not stop the census)
            print(f"{folder.name:<14} NON CHARGÉ ({type(error).__name__}: {error}) : manifeste laissé tel quel")
            values = {"name": folder.name, **tomllib.loads(manifest.read_text(encoding="utf-8"))["module"]}
            results.append((values, None))
            continue
        write_manifest(folder, values)
        results.append((values, routes))
        detail = "" if routes is None else f" {values['framework']:<8} santé={values['health'] or '-'} routes={len(routes)}"
        print(f"{values['name']:<14} {values.get('kind', 'service'):<12}{detail}")
    docs_dir.mkdir(exist_ok=True)
    (docs_dir / "routes.md").write_text(routes_markdown(results), encoding="utf-8", newline="\n")
    registry = {info.name: info for info in (read_manifest(m) for m in sorted(modules_dir.glob("*/module.toml")))}
    (docs_dir / "modules.md").write_text(modules_markdown(registry), encoding="utf-8", newline="\n")
    print(f"-> {docs_dir / 'routes.md'}\n-> {docs_dir / 'modules.md'}")


if __name__ == "__main__":
    main()
