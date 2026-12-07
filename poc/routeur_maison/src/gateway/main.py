"""
Routeur général.

Une seule route relaie /api/<module>/<chemin> vers le module, quel que soit son framework :
le routeur coupe l'adresse, transmet la requête, et c'est le module qui trouve sa route.

On s'adapte aux modules, pas l'inverse :
- leurs routes restent telles quelles (préfixe propre compris) ;
- leurs ERREURS sont remises au format commun (gateway.errors) ;
- leurs réponses réussies passent sans retouche : leur forme appartient au module et à sa version ;
- une redirection sans préfixe est corrigée (en-tête Location) ;
- un module sans route de santé est jugé vivant s'il répond.

Lancement : uvicorn gateway.main:app --app-dir src --port 8000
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
from .registry import ModuleInfo, read_manifests

METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
# Headers tied to one HTTP connection: httpx recomputes them, they must not be copied.
HOP_HEADERS = {"host", "content-length", "transfer-encoding", "connection", "keep-alive", "content-encoding"}


def create_app(mode: str | None = None, registry: dict[str, ModuleInfo] | None = None) -> FastAPI:
    mode = mode or os.getenv("GATEWAY_MODE", "local")
    clients: dict[str, ModuleClient] = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with AsyncExitStack() as stack:
            modules = registry if registry is not None else read_manifests()
            for info in modules.values():
                client = ModuleClient(info, mode)
                stack.push_async_callback(client.aclose)
                if mode == "local":
                    await enter_lifespan(client.app, stack)
                clients[info.name] = client
            yield
        clients.clear()

    # FastAPI's automatic /openapi.json and /docs are turned off: ours are built below,
    # with the routes of every module (gateway.openapi).
    app = FastAPI(title="Routeur général", lifespan=lifespan, openapi_url=None, docs_url=None, redoc_url=None)

    @app.get("/openapi.json", include_in_schema=False)
    async def openapi() -> dict:
        base = get_openapi(title=app.title, version=app.version, routes=app.routes)
        return await merged_openapi(base, clients)

    @app.get("/docs", include_in_schema=False)
    def docs() -> HTMLResponse:
        return get_swagger_ui_html(openapi_url="/openapi.json", title="Routeur général · Swagger")

    @app.get("/api/modules")
    def list_modules() -> dict:
        return {
            name: {"framework": c.info.framework, "mode": mode, "health": c.info.health or None}
            for name, c in clients.items()
        }

    @app.get("/api/health")
    async def health() -> dict:
        states = {name: await probe(client) for name, client in clients.items()}
        status = "ok" if all(state == "ok" for state in states.values()) else "degraded"
        return {"status": status, "modules": states}

    # Hidden from Swagger: the real module routes are listed there instead.
    @app.api_route("/api/{module}/{path:path}", methods=METHODS, include_in_schema=False)
    async def forward(module: str, path: str, request: Request) -> Response:
        client = clients.get(module)
        if client is None:
            return JSONResponse(error_body(404, f"Module inconnu : {module}", module), status_code=404)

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

        if reply.status_code >= 400:
            detail = extract_detail(reply.status_code, reply.headers.get("content-type", ""), reply.content)
            return JSONResponse(error_body(reply.status_code, detail, module), status_code=reply.status_code, headers=trace)

        out_headers = {k: v for k, v in reply.headers.items() if k.lower() not in HOP_HEADERS}
        if "location" in out_headers:
            out_headers["location"] = prefix_location(out_headers["location"], module, client.base_url)
        out_headers.update(trace)
        return Response(content=reply.content, status_code=reply.status_code, headers=out_headers)

    return app


async def probe(client: ModuleClient) -> str:
    """'ok' or 'down'. With a health route: it must answer 200. Without: any answer below 500."""
    path = client.info.health or "/"
    try:
        reply = await client.request("GET", path)
    except httpx.TransportError:
        return "down"
    if client.info.health:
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
