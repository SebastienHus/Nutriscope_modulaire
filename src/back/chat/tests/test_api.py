"""
La recherche de produits sans modèle de langage (GET /api/produits), avec un faux catalogue :
TestClient sans `with`, donc sans lifespan, et state rempli à la main.
"""

import pytest
from fastapi.testclient import TestClient

from chat.api import app, state


class FakeCatalog:
    def __init__(self):
        self.calls = []

    def search(self, name=None, code=None, limit=3):
        self.calls.append({"name": name, "code": code, "limit": limit})
        return 1, [{"code": "3017620422003", "nom": "Nutella"}]


@pytest.fixture()
def catalog():
    state["catalog"] = FakeCatalog()
    yield state["catalog"]
    state.clear()


@pytest.mark.parametrize("q, expected", [
    ("3017620422003", {"name": None, "code": "3017620422003"}),  # a barcode: exact code, not a word of the name
    ("pâte à tartiner", {"name": "pâte à tartiner", "code": None}),
])
def test_query_goes_to_the_right_search(catalog, q, expected):
    response = TestClient(app).get("/api/produits", params={"q": q, "limit": 5})
    assert response.status_code == 200
    assert response.json() == {"total": 1, "produits": [{"code": "3017620422003", "nom": "Nutella"}]}
    assert catalog.calls == [{**expected, "limit": 5}]


def test_a_one_letter_query_is_refused_before_searching(catalog):
    # "a" would match most of the catalogue: refused at the edge, the catalogue is not queried.
    assert TestClient(app).get("/api/produits", params={"q": "a"}).status_code == 422
    assert catalog.calls == []
