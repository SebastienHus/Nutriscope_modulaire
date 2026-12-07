"""
Parler à un module : le « double système ».

    mode "local"   : l'application du module est importée et appelée directement,
                     sans réseau (httpx.ASGITransport / httpx.WSGITransport).
                     → notebooks, tests, développement.
    mode "network" : requête HTTP vers l'url du manifeste.
                     → stack Docker, un conteneur par module.

Dans les deux cas, le routeur appelle la même méthode `request(...)`.
"""

from contextlib import AsyncExitStack

import httpx
from fastapi.concurrency import run_in_threadpool

from .registry import ModuleInfo, load_app


class ModuleClient:
    def __init__(self, info: ModuleInfo, mode: str):
        self.info = info
        self.app = None
        self._async: httpx.AsyncClient | None = None
        self._sync: httpx.Client | None = None

        if mode == "network":
            self.base_url = info.url
            self._async = httpx.AsyncClient(base_url=info.url, timeout=info.timeout)
            return

        self.base_url = f"http://{info.name}"  # never resolved: no network in local mode
        self.app = load_app(info.entrypoint, info.factory)
        if info.interface == "asgi":
            # raise_app_exceptions=False: a crash inside the module becomes a 500 response,
            # which the router then normalizes like any other error.
            transport = httpx.ASGITransport(app=self.app, raise_app_exceptions=False)
            self._async = httpx.AsyncClient(transport=transport, base_url=self.base_url)
        else:
            # WSGITransport only works with the synchronous client.
            self._sync = httpx.Client(transport=httpx.WSGITransport(app=self.app), base_url=self.base_url)

    async def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        if self._sync is not None:
            # Flask is synchronous: run the call in a thread so the router keeps serving others.
            return await run_in_threadpool(self._sync.request, method, url, **kwargs)
        return await self._async.request(method, url, **kwargs)

    async def aclose(self) -> None:
        if self._async is not None:
            await self._async.aclose()
        if self._sync is not None:
            self._sync.close()


async def enter_lifespan(app, stack: AsyncExitStack) -> None:
    """
    In local mode ASGITransport does NOT run the module's startup (lifespan):
    the router does it itself. Supported for FastAPI/Starlette modules,
    which expose their lifespan as app.router.lifespan_context.
    """
    lifespan_context = getattr(getattr(app, "router", None), "lifespan_context", None)
    if lifespan_context is not None:
        await stack.enter_async_context(lifespan_context(app))
