"""
Les routes du RAG, sans index ni modèle : rechercher() et repondre_source() sont remplacées
par des fausses (dependency_overrides), sauf quand c'est la vraie fonction qu'on veut tester.
"""

import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from rag.api import app, get_chercher, get_repondre

FICHE = {"id": "fiche:3017620422003", "score": 0.81, "texte": "Nutella…", "metadonnees": {"nom": "Nutella"}}


@pytest.fixture()
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_recherche_turns_the_query_string_into_the_contract_call(client):
    # The route only translates: ?rayon=… becomes Chroma's `where` filter, the result passes through.
    calls = []
    app.dependency_overrides[get_chercher] = lambda: lambda q, k, filtres: calls.append((q, k, filtres)) or [FICHE]
    response = client.get("/recherche", params={"q": "pâte à tartiner", "k": 2, "rayon": "Boissons"})
    assert response.status_code == 200
    assert response.json() == [FICHE]
    assert calls == [("pâte à tartiner", 2, {"rayon": "Boissons"})]


def test_recherche_rejects_k_outside_the_contract_without_searching(client):
    # Contract of the TP 19: 1 <= k <= 20. Checked at the edge, the index is never queried.
    calls = []
    app.dependency_overrides[get_chercher] = lambda: lambda *args, **kwargs: calls.append(args) or []
    assert client.get("/recherche", params={"q": "sucre", "k": 21}).status_code == 422
    assert calls == []


def test_reponse_matches_what_repondre_source_really_returns(client):
    # The REAL function, on a medical question: refused by code, with no search and no model call.
    # Guards the response model against drifting from the function's dictionary.
    response = client.post("/reponse", json={"question": "Je suis diabétique, puis-je manger du Nutella ?"})
    assert response.status_code == 200
    assert response.json()["refus"] is True
    assert response.json()["fiches_fournies"] == []


def test_reponse_with_the_model_down_is_a_503_not_a_crash(client):
    def model_down(question, k):
        raise openai.APIConnectionError(request=httpx.Request("POST", "http://127.0.0.1:11434"))
    app.dependency_overrides[get_repondre] = lambda: model_down
    response = client.post("/reponse", json={"question": "Combien de sucres dans le Nutella ?"})
    assert response.status_code == 503
    assert "ne répond pas" in response.json()["detail"]
