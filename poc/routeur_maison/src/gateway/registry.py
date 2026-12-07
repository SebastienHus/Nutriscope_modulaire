"""
Registre des modules, construit à partir des manifestes module.toml.

Le routeur ne lit QUE les manifestes : il ne connaît aucune route des modules.
Les manifestes sont écrits par le script de recensement (gateway.scan) et corrigeables à la main.
"""

import importlib
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

MODULES_DIR = Path(__file__).resolve().parents[1] / "modules"


@dataclass(frozen=True)
class ModuleInfo:
    name: str
    framework: str   # informative: fastapi | flask | starlette | asgi | wsgi
    interface: str   # what the router needs in local mode: "asgi" or "wsgi"
    entrypoint: str  # "package.module:attribute", imported in local mode
    url: str = ""    # used in network mode (containers): http://<service>:8000
    health: str = "" # health route of the module, "" if it has none
    openapi: str = ""  # where the module publishes its OpenAPI, "" if it does not
    routes: tuple[str, ...] = ()  # "GET /v1/x/{id}": used for Swagger when there is no OpenAPI


def read_manifests(modules_dir: Path = MODULES_DIR) -> dict[str, ModuleInfo]:
    registry = {}
    for manifest in sorted(modules_dir.glob("*/module.toml")):
        data = tomllib.loads(manifest.read_text(encoding="utf-8"))["module"]
        info = ModuleInfo(
            name=data["name"],
            framework=data["framework"],
            interface=data["interface"],
            entrypoint=data["entrypoint"],
            # The manifest holds the Docker address; an environment variable overrides it
            # (e.g. GATEWAY_URL_DEMO_FLASK=http://127.0.0.1:8102 to run outside Docker).
            url=os.getenv(f"GATEWAY_URL_{data['name'].upper()}", data.get("url", "")),
            health=data.get("health", ""),
            openapi=data.get("openapi", ""),
            routes=tuple(data.get("routes", [])),
        )
        registry[info.name] = info
    return registry


def load_app(entrypoint: str):
    """'modules.demo_flask.app:app' → the `app` object of that Python module."""
    module_path, attribute = entrypoint.split(":")
    return getattr(importlib.import_module(module_path), attribute)
