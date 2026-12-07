"""
La route du scanner, sans modèle de vision.
"""

import pytest
from fastapi.testclient import TestClient

from scanner_etiquettes.api import TAILLE_MAX_OCTETS, app, get_scanner


@pytest.fixture()
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_the_uploaded_file_reaches_the_scanner_byte_for_byte(client):
    # Multipart → bytes: the scanner must receive exactly the photo, and its contract comes back untouched.
    received = []
    app.dependency_overrides[get_scanner] = lambda: lambda octets: received.append(octets) or {"statut": "non_verifie"}
    photo = b"\x89PNG\r\n\x1a\n" + bytes(range(256))
    response = client.post("/etiquettes", files={"image": ("etiquette.png", photo, "image/png")})
    assert response.status_code == 200
    assert response.json() == {"statut": "non_verifie"}
    assert received == [photo]


def test_a_fake_image_gets_the_contract_with_an_alert_and_no_model_call(client):
    # The REAL scanner: a text file is refused before the model (0 call), and the answer is still the contract.
    response = client.post("/etiquettes", files={"image": ("note.txt", b"pas une image", "text/plain")})
    assert response.status_code == 200
    body = response.json()
    assert body["statut"] == "illisible"
    assert body["mesures"]["appels_modele"] == 0
    assert any(alerte.startswith("image refusée") for alerte in body["alertes"])


def test_a_file_too_heavy_is_refused_before_scanning(client):
    calls = []
    app.dependency_overrides[get_scanner] = lambda: lambda octets: calls.append(1) or {}
    response = client.post("/etiquettes", files={"image": ("lourde.jpg", b"0" * (TAILLE_MAX_OCTETS + 1), "image/jpeg")})
    assert response.status_code == 413
    assert calls == []
