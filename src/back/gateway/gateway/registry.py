"""
Registre des modules, construit à partir des manifestes src/back/<module>/module.toml.

Le routeur ne lit QUE les manifestes : il ne connaît aucune route des modules.
Les manifestes sont complétés par le script de recensement (gateway.scan) et corrigeables à la main.

Un dossier de module peut ne contenir que son module.toml : `pythonpath` et `entrypoint`
pointent alors vers le code là où il est. On déplace le code plus tard, quand on y touche.

Tous les modules ne sont pas des services : seuls ceux de type "service" reçoivent des requêtes.
Une bibliothèque ou un job est seulement listé (/api/modules, docs/modules.md), avec son origine.
"""

import importlib
import os
import re
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

MODULES_DIR = Path(__file__).resolve().parents[2]  # src/back/
KINDS = ("service", "bibliotheque", "job")


@dataclass(frozen=True)
class ModuleInfo:
    name: str
    framework: str = ""   # informative: fastapi | flask | starlette | asgi | wsgi
    interface: str = ""   # what the router needs in local mode: "asgi" or "wsgi"
    entrypoint: str = ""  # "package.module:attribute", imported in local mode
    url: str = ""         # used in network mode (containers): http://<service>:8000
    health: str = ""      # liveness route of the module, "" if it has none
    ready: str = ""       # readiness route (its dependencies answer), "" to reuse `health`
    openapi: str = ""     # where the module publishes its OpenAPI, "" if it does not
    routes: tuple[str, ...] = ()  # "GET /v1/x/{id}": used for Swagger when there is no OpenAPI
    factory: bool = False  # entrypoint is a function that builds the app (create_app)
    timeout: float = 5.0   # seconds, network mode: a language model needs far more than 5 s
    kind: str = "service"  # service | bibliotheque | job
    origine: str = ""      # collectif (to redo myself one day) | perso | mixte
    tp: tuple[int, ...] = ()
    summary: str = ""
    pythonpath: tuple[Path, ...] = ()  # folders added to sys.path, resolved from the module folder
    depends_on: tuple[str, ...] = ()   # other modules whose code this one imports
    profil: str = ""       # "" = always loaded; "demo" = only when GATEWAY_PROFILS contains demo
    # "POST /predictions" → what it will do. The router answers 501 until the module serves it.
    planned: dict[str, str] = field(default_factory=dict)
    # "POST /etiquettes" → what is missing. The answer passes, flagged X-Implementation: partial.
    partial: dict[str, str] = field(default_factory=dict)

    def route_status(self, method: str, path: str) -> tuple[str, str]:
        """('planned' | 'partial' | '', note) for a request to this module."""
        for status, routes in (("planned", self.planned), ("partial", self.partial)):
            for route, note in routes.items():
                route_method, template = route.split(" ", 1)
                if route_method == method and _matches(template, path):
                    return status, note
        return "", ""


def _matches(template: str, path: str) -> bool:
    """'/predictions/{code}' matches '/predictions/3017620422003'."""
    pattern = re.sub(r"\\{\w+\\}", "[^/]+", re.escape(template.rstrip("/")))
    return re.fullmatch(pattern, path.rstrip("/")) is not None


def active_profiles() -> set[str]:
    return {p.strip() for p in os.getenv("GATEWAY_PROFILS", "").split(",") if p.strip()}


def read_manifest(manifest: Path) -> ModuleInfo:
    data = tomllib.loads(manifest.read_text(encoding="utf-8"))["module"]
    folder = manifest.parent
    name = data.get("name", folder.name)
    kind = data.get("kind", "service")
    if kind not in KINDS:
        raise ValueError(f"{manifest} : kind doit valoir {' | '.join(KINDS)}, pas {kind!r}")
    return ModuleInfo(
        name=name,
        framework=data.get("framework", ""),
        interface=data.get("interface", "asgi"),
        entrypoint=data.get("entrypoint", ""),
        # The manifest holds the Docker address; an environment variable overrides it
        # (e.g. GATEWAY_URL_RAG=http://127.0.0.1:8102 to run outside Docker).
        url=os.getenv(f"GATEWAY_URL_{name.upper()}", data.get("url", "")),
        health=data.get("health", ""),
        ready=data.get("ready", ""),
        openapi=data.get("openapi", ""),
        routes=tuple(data.get("routes", [])),
        factory=data.get("factory", False),
        timeout=float(data.get("timeout", 5.0)),
        kind=kind,
        origine=data.get("origine", ""),
        tp=tuple(data.get("tp", [])),
        summary=data.get("summary", ""),
        pythonpath=tuple((folder / p).resolve() for p in data.get("pythonpath", ["."])),
        depends_on=tuple(data.get("depends_on", [])),
        profil=data.get("profil", ""),
        planned=dict(data.get("planned", {})),
        partial=dict(data.get("partial", {})),
    )


def read_manifests(modules_dir: Path = MODULES_DIR, profiles: set[str] | None = None) -> dict[str, ModuleInfo]:
    """
    Every module whose profile is active. A module with a profile ("demo") that is not active
    is not loaded at all: absent from /api/modules and /api/health rather than "down".
    """
    profiles = active_profiles() if profiles is None else profiles
    registry = {}
    for manifest in sorted(modules_dir.glob("*/module.toml")):
        info = read_manifest(manifest)
        if info.profil and info.profil not in profiles and "*" not in profiles:  # "*" : tous (chemins, tests)
            continue
        registry[info.name] = info
    return registry


def add_module_paths(registry: dict[str, ModuleInfo]) -> None:
    """
    Puts every module's code folders on sys.path (local mode, tests, notebooks).

    The collective code is one Python package, `nutriscope`, now cut across several module
    folders. With every folder on sys.path, `import nutriscope.catalog` keeps working
    wherever catalog.py lives: a package without __init__.py spans folders (PEP 420).
    """
    for info in registry.values():
        for folder in info.pythonpath:
            if str(folder) not in sys.path:
                sys.path.append(str(folder))


def load_app(entrypoint: str, factory: bool = False):
    """'nutriscope_api.main:create_app' → the object, called first when it is a factory."""
    module_path, attribute = entrypoint.split(":")
    target = getattr(importlib.import_module(module_path), attribute)
    return target() if factory else target
