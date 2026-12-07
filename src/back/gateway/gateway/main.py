"""
Routeur général de NutriScope : le seul point d'entrée du front.

Une seule route relaie /api/<module>/<chemin> vers le module, quel que soit son framework :
le routeur coupe l'adresse, transmet la requête, et c'est le module qui trouve sa route.

On s'adapte aux modules, pas l'inverse :
- leurs routes restent telles quelles (préfixe propre compris) ;
- leurs ERREURS sont remises au format commun (gateway.errors) ;
- leurs réponses réussies passent sans retouche : leur forme appartient au module et à sa version ;
- une redirection sans préfixe est corrigée (en-tête Location) ;
- un module sans route de santé est jugé vivant s'il répond ;
- un module qui ne démarre pas (import, base absente…) est mis de côté : les autres servent quand même ;
- une route PRÉVUE dans le manifeste (planned) répond 501 tant que le module ne la sert pas ;
  une route PARTIELLE (partial) passe, marquée X-Implementation: partial.

Supervision (TP 29) : /health (le routeur tourne), /ready (tous les services sont prêts, 503 sinon),
/api/health (l'état de chaque module), /api/modules (la liste, avec l'origine de chaque module).

Lancement : uvicorn gateway.main:app --app-dir src/back/gateway --port 8100
            GATEWAY_MODE=network pour passer par les url des manifestes (conteneurs).
"""

import os
import time
from contextlib import AsyncExitStack, asynccontextmanager
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.openapi.utils import get_openapi
from fastapi.responses import HTMLResponse, JSONResponse

from .client import ModuleClient, enter_lifespan
from .errors import error_body, extract_detail
from .openapi import merged_openapi
from .registry import ModuleInfo, add_module_paths, read_manifests

METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
# Headers tied to one HTTP connection: httpx recomputes them, they must not be copied.
HOP_HEADERS = {"host", "content-length", "transfer-encoding", "connection", "keep-alive", "content-encoding"}


def create_app(mode: str | None = None, registry: dict[str, ModuleInfo] | None = None) -> FastAPI:
    mode = mode or os.getenv("GATEWAY_MODE", "local")
    modules: dict[str, ModuleInfo] = {}
    clients: dict[str, ModuleClient] = {}
    failed: dict[str, str] = {}  # module → why it did not start

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with AsyncExitStack() as stack:
            modules.update(registry if registry is not None else read_manifests())
            if mode == "local":
                add_module_paths(modules)
            for info in modules.values():
                if info.kind != "service":
                    continue
                try:
                    client = ModuleClient(info, mode)
                    stack.push_async_callback(client.aclose)
                    if mode == "local":
                        await enter_lifespan(client.app, stack)
                except Exception as error:  # noqa: BLE001  (any failure stays inside its module)
                    failed[info.name] = f"{type(error).__name__}: {error}"
                    continue
                clients[info.name] = client
            yield
        modules.clear()
        clients.clear()
        failed.clear()

    # FastAPI's automatic /openapi.json and /docs are turned off: ours are built below,
    # with the routes of every module (gateway.openapi).
    app = FastAPI(title="NutriScope · routeur général", lifespan=lifespan,
                  openapi_url=None, docs_url=None, redoc_url=None)

    @app.get("/openapi.json", include_in_schema=False)
    async def openapi() -> dict:
        base = get_openapi(title=app.title, version=app.version, routes=app.routes)
        return await merged_openapi(base, clients, modules, failed)

    @app.get("/docs", include_in_schema=False)
    def docs() -> HTMLResponse:
        return get_swagger_ui_html(openapi_url="/openapi.json", title="NutriScope · Swagger")

    @app.get("/health", tags=["routeur"], summary="Le routeur tourne-t-il ?")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/ready", tags=["routeur"], summary="Tous les services sont-ils prêts ? (503 sinon)")
    async def ready() -> JSONResponse:
        states = await service_states(ready_route=True)
        ok = all(state == "ok" for state in states.values())
        return JSONResponse({"status": "ok" if ok else "degraded", "modules": states}, status_code=200 if ok else 503)

    @app.get("/api/modules", tags=["routeur"], summary="Les modules, leur type et leur origine")
    def list_modules() -> dict:
        return {name: describe(info) for name, info in modules.items()}

    @app.get("/api/health", tags=["routeur"], summary="L'état de chaque service")
    async def api_health() -> dict:
        states = await service_states(ready_route=False)
        status = "ok" if all(state == "ok" for state in states.values()) else "degraded"
        return {"status": status, "modules": states}

    def describe(info: ModuleInfo) -> dict:
        if info.kind != "service":
            state = "non routé"
        elif info.name in failed:
            state = f"échec au démarrage : {failed[info.name]}"
        else:
            state = "chargé"
        return {"kind": info.kind, "origine": info.origine, "tp": list(info.tp), "summary": info.summary,
                "framework": info.framework or None, "mode": mode, "state": state,
                "health": info.health or None, "depends_on": list(info.depends_on),
                "planned": info.planned, "partial": info.partial}

    async def service_states(ready_route: bool) -> dict[str, str]:
        states = {name: await probe(client, ready_route) for name, client in clients.items()}
        states.update({name: "down" for name in failed})
        return dict(sorted(states.items()))

    # Hidden from Swagger: the real module routes are listed there instead.
    @app.api_route("/api/{module}/{path:path}", methods=METHODS, include_in_schema=False)
    async def forward(module: str, path: str, request: Request) -> Response:
        info = modules.get(module)
        status, note = info.route_status(request.method, "/" + path) if info else ("", "")
        client = clients.get(module)
        if client is None:
            return not_implemented(module, note) if status == "planned" else unreachable(module)

        url = "/" + path + (f"?{request.url.query}" if request.url.query else "")
        headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP_HEADERS}
        start = time.perf_counter()
        try:
            reply = await client.request(request.method, url, headers=headers, content=await request.body())
        except httpx.TimeoutException:
            return JSONResponse(error_body(504, f"Le module {module} ne répond pas à temps", module), status_code=504)
        except httpx.TransportError:
            return JSONResponse(error_body(503, f"Module {module} injoignable", module), status_code=503)
        trace = {"X-Module": module, "X-Process-Time-Ms": f"{(time.perf_counter() - start) * 1000:.1f}"}

        if status == "planned" and reply.status_code in (404, 405):
            return not_implemented(module, note)  # declared in the manifest, not served by the module yet
        if reply.status_code >= 400:
            detail = extract_detail(reply.status_code, reply.headers.get("content-type", ""), reply.content)
            return JSONResponse(error_body(reply.status_code, detail, module), status_code=reply.status_code, headers=trace)

        out_headers = {k: v for k, v in reply.headers.items() if k.lower() not in HOP_HEADERS}
        if "location" in out_headers:
            out_headers["location"] = prefix_location(out_headers["location"], module, client.base_url)
        out_headers.update(trace)
        if status == "partial":
            out_headers["X-Implementation"] = "partial"  # what is missing: /api/modules → partial
        return Response(content=reply.content, status_code=reply.status_code, headers=out_headers)

    def not_implemented(module: str, note: str) -> JSONResponse:
        return JSONResponse(error_body(501, f"Pas encore implémenté : {note}", module), status_code=501,
                            headers={"X-Module": module, "X-Implementation": "planned"})

    def unreachable(module: str) -> JSONResponse:
        if module in failed:
            detail = f"Le module {module} n'a pas démarré ({failed[module]})"
            return JSONResponse(error_body(503, detail, module), status_code=503)
        if module in modules:
            detail = f"Le module {module} est une {modules[module].kind} : il n'a pas de routes"
            return JSONResponse(error_body(404, detail, module), status_code=404)
        return JSONResponse(error_body(404, f"Module inconnu : {module}", module), status_code=404)

    return app


async def probe(client: ModuleClient, ready_route: bool = False) -> str:
    """'ok' or 'down'. With a health (or ready) route: it must answer 200. Without: any answer below 500."""
    route = (client.info.ready or client.info.health) if ready_route else client.info.health
    try:
        reply = await client.request("GET", route or "/")
    except httpx.TransportError:
        return "down"
    if route:
        return "ok" if reply.status_code == 200 else "down"
    return "ok" if reply.status_code < 500 else "down"


def prefix_location(location: str, module: str, base_url: str) -> str:
    """'/v2/substituts/1' sent by the module becomes '/api/<module>/v2/substituts/1'."""
    parts = urlsplit(location)
    if parts.netloc and parts.netloc != urlsplit(base_url).netloc:
        return location  # points to another site: leave it alone
    if not parts.path.startswith("/"):
        return location  # relative address: still correct behind the prefix
    return f"/api/{module}{parts.path}" + (f"?{parts.query}" if parts.query else "")


app = create_app()
