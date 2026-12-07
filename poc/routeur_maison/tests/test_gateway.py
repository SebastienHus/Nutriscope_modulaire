"""
Le routeur général, appelé comme le ferait le front, avec les trois modules en mode local.
"""

import pytest
from fastapi.testclient import TestClient

from gateway.main import create_app
from gateway.registry import ModuleInfo, read_manifests

MODULES = sorted(read_manifests())
NUTELLA = "3017620422003"


@pytest.fixture(scope="module")
def client():
    # `with` runs the router's lifespan, which loads the modules and runs THEIR lifespans.
    with TestClient(create_app(mode="local")) as c:
        yield c


@pytest.mark.parametrize("v1, v2", [
    (f"/api/demo_fastapi/api/v1/produits/{NUTELLA}", f"/api/demo_fastapi/api/v2/produits/{NUTELLA}"),
    (f"/api/demo_flask/v1/scores/{NUTELLA}", f"/api/demo_flask/v2/scores/{NUTELLA}"),
    (f"/api/demo_brut/v1/substituts/{NUTELLA}", f"/api/demo_brut/v2/substituts/{NUTELLA}"),
])
def test_each_module_serves_both_versions_untouched(client, v1, v2):
    # The router knows no route and no version: it forwards, the module answers.
    # For demo_fastapi this also proves its lifespan ran (otherwise: 500, no catalogue).
    r1, r2 = client.get(v1), client.get(v2)
    assert r1.status_code == r2.status_code == 200
    assert r1.json() != r2.json()  # v2 has its own shape, passed through as is


@pytest.mark.parametrize("module", MODULES)
def test_unknown_route_has_the_common_error_format(client, module):
    # Conformity test: JSON (FastAPI), HTML (Flask) or plain text (raw) → one same shape.
    response = client.get(f"/api/{module}/route/inexistante")
    assert response.status_code == 404
    assert response.json() == {"detail": response.json()["detail"], "code": "not_found", "module": module}


def test_module_message_survives_normalization(client):
    # Real Flask HTML page, end to end: the module's own sentence must reach the caller.
    response = client.get("/api/demo_flask/v1/scores/000")
    assert response.json()["detail"] == "Aucun score pour 000"


def test_redirect_gets_the_module_prefix(client):
    # demo_brut redirects to "/v2/..."; without the fix the caller would leave the router.
    response = client.get(f"/api/demo_brut/latest/substituts/{NUTELLA}", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == f"/api/demo_brut/v2/substituts/{NUTELLA}"


def test_unknown_module_is_a_404_in_the_same_format(client):
    response = client.get("/api/rien/v1/x")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_health_summarizes_every_module(client):
    # demo_flask has /sante, demo_brut no health route at all: both must still be "ok".
    assert client.get("/api/health").json() == {"status": "ok", "modules": {m: "ok" for m in MODULES}}


def test_swagger_lists_every_module_with_the_common_error(client):
    # Three sources: FastAPI's own OpenAPI, Flask routes found by the scan, routes written by hand.
    paths = client.get("/openapi.json").json()["paths"]
    for path in ("/api/demo_fastapi/api/v2/produits/{code}",
                 "/api/demo_flask/v2/scores/{code}",
                 "/api/demo_brut/v2/substituts/{code}"):
        assert path in paths
    # FastAPI documents its 422 as HTTPValidationError; the router really answers ErreurCommune.
    error_schema = paths["/api/demo_fastapi/api/v1/produits/{code}"]["get"]["responses"]["422"]
    assert error_schema["content"]["application/json"]["schema"]["$ref"] == "#/components/schemas/ErreurCommune"


def test_unreachable_module_gives_503_and_degraded_health():
    # Network mode, nothing listening on that port: a module down must not crash the router.
    down = ModuleInfo(name="demo_down", framework="fastapi", interface="asgi", entrypoint="", url="http://127.0.0.1:9")
    with TestClient(create_app(mode="network", registry={"demo_down": down})) as c:
        response = c.get("/api/demo_down/health")
        assert response.status_code == 503
        assert response.json()["code"] == "unavailable"
        assert c.get("/api/health").json()["status"] == "degraded"
