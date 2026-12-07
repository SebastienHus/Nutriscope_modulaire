"""
Le routeur général, appelé comme le ferait le front, avec les modules de démo en mode local
(tests/fixtures/modules : trois frameworks différents et une bibliothèque sans routes).
"""

from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from gateway.main import create_app
from gateway.registry import ModuleInfo, read_manifests

FIXTURES = Path(__file__).parent / "fixtures" / "modules"
REGISTRY = read_manifests(FIXTURES)
SERVICES = sorted(name for name, info in REGISTRY.items() if info.kind == "service")
NUTELLA = "3017620422003"


@pytest.fixture(scope="module")
def client():
    # `with` runs the router's lifespan, which loads the modules and runs THEIR lifespans.
    with TestClient(create_app(mode="local", registry=REGISTRY)) as c:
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


@pytest.mark.parametrize("module", SERVICES)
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


def test_library_is_listed_with_its_origin_but_never_routed(client):
    # A folder holding only its module.toml: visible from the front, with no route to call.
    listed = client.get("/api/modules").json()["demo_biblio"]
    assert (listed["kind"], listed["origine"], listed["state"]) == ("bibliotheque", "collectif", "non routé")
    response = client.get("/api/demo_biblio/x")
    assert response.status_code == 404
    assert "bibliotheque" in response.json()["detail"]


@pytest.mark.parametrize("url", [
    "/api/demo_biblio/analyses/boissons",          # library: no app at all, the router answers
    f"/api/demo_fastapi/api/v3/produits/{NUTELLA}",  # service: the module's 404 becomes a 501
])
def test_planned_route_answers_501_with_what_it_will_do(client, url):
    # The front shows "pas encore implémenté" from the status alone, with no list of its own to keep.
    response = client.get(url)
    assert response.status_code == 501
    assert response.json()["code"] == "not_implemented"
    assert "Pas encore implémenté" in response.json()["detail"]


def test_partial_route_answers_and_is_flagged(client):
    response = client.get(f"/api/demo_fastapi/api/v2/produits/{NUTELLA}")
    assert response.status_code == 200
    assert response.headers["x-implementation"] == "partial"
    assert client.get("/api/modules").json()["demo_fastapi"]["partial"]  # what is missing, for the banner


def test_module_of_an_inactive_profile_is_not_loaded_at_all(client):
    # Not "down" (which would make production "degraded"): simply absent.
    assert "demo_vitrine" not in client.get("/api/modules").json()
    assert "demo_vitrine" not in client.get("/api/health").json()["modules"]
    with TestClient(create_app(mode="local", registry=read_manifests(FIXTURES, profiles={"demo"}))) as c:
        assert c.get("/api/health").json()["modules"]["demo_vitrine"] == "ok"


def test_health_summarizes_every_service(client):
    # demo_flask has /sante, demo_brut no health route at all: both must still be "ok".
    assert client.get("/api/health").json() == {"status": "ok", "modules": {m: "ok" for m in SERVICES}}
    assert client.get("/ready").status_code == 200


def test_swagger_lists_every_module_with_the_common_error(client):
    # Three sources: FastAPI's own OpenAPI, Flask routes found by the scan, routes written by hand.
    spec = client.get("/openapi.json").json()
    for path in ("/api/demo_fastapi/api/v2/produits/{code}",
                 "/api/demo_flask/v2/scores/{code}",
                 "/api/demo_brut/v2/substituts/{code}"):
        assert path in spec["paths"]
    # FastAPI documents its 422 as HTTPValidationError; the router really answers ErreurCommune.
    error_schema = spec["paths"]["/api/demo_fastapi/api/v1/produits/{code}"]["get"]["responses"]["422"]
    assert error_schema["content"]["application/json"]["schema"]["$ref"] == "#/components/schemas/ErreurCommune"
    # The origin shows next to the routes, in the module's tag.
    tags = {tag["name"]: tag["description"] for tag in spec["tags"]}
    assert "origine : **collectif**" in tags["demo_flask"]


def test_module_that_fails_to_start_does_not_take_the_others_down():
    # An import error (missing dependency, typo in the entrypoint) stays inside its module.
    broken = replace(REGISTRY["demo_fastapi"], name="demo_casse", entrypoint="modules.inexistant:app")
    with TestClient(create_app(mode="local", registry={**REGISTRY, "demo_casse": broken})) as c:
        assert c.get(f"/api/demo_flask/v1/scores/{NUTELLA}").status_code == 200
        response = c.get("/api/demo_casse/health")
        assert response.status_code == 503
        assert "n'a pas démarré" in response.json()["detail"]
        assert c.get("/ready").status_code == 503


def test_unreachable_module_gives_503_and_degraded_health():
    # Network mode, nothing listening on that port: a module down must not crash the router.
    down = ModuleInfo(name="demo_down", framework="fastapi", interface="asgi", entrypoint="", url="http://127.0.0.1:9")
    with TestClient(create_app(mode="network", registry={"demo_down": down})) as c:
        response = c.get("/api/demo_down/health")
        assert response.status_code == 503
        assert response.json()["code"] == "unavailable"
        assert c.get("/api/health").json()["status"] == "degraded"
