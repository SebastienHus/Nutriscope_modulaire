"""
Le cadrage, sur un petit sommaire de test écrit dans un dossier temporaire, puis sur le vrai.
Un test par risque réel.
"""

import pytest
from fastapi.testclient import TestClient

from cadrage.app import app, get_cadrage
from cadrage.lecture import Cadrage

SOMMAIRE = """
[[section]]
id = "besoins"
titre = "Besoins"
competence = "C1.1"
  [[section.document]]
  id = "personas"
  fichier = "besoins/personas.md"
  titre = "Personas"
  [[section.document]]
  id = "absent"
  fichier = "besoins/jamais_ecrit.md"
  titre = "Pas encore écrit"
  [[section.fichier]]
  fichier = "besoins/kpi.xlsx"
  titre = "Tableur"
"""

PERSONAS = """# Personas

Voir le [compte-rendu](annexes/recap_entretien.md) et [le site](https://example.org).

![image](../img/personae.jpg)

![schéma perdu](../img/absente.png)

Fin."""


@pytest.fixture()
def client(tmp_path):
    (tmp_path / "sommaire.toml").write_text(SOMMAIRE, encoding="utf-8")
    docs = tmp_path / "documents"
    (docs / "besoins").mkdir(parents=True)
    (docs / "img").mkdir()
    (docs / "besoins" / "personas.md").write_text(PERSONAS, encoding="utf-8")
    (docs / "besoins" / "kpi.xlsx").write_bytes(b"PK")
    (docs / "img" / "personae.jpg").write_bytes(b"\xff\xd8")
    (tmp_path / "secret.txt").write_text("hors du dossier", encoding="utf-8")
    app.dependency_overrides[get_cadrage] = lambda: Cadrage(tmp_path / "sommaire.toml", docs)
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_a_document_not_written_yet_does_not_bring_the_menu_down(client):
    response = client.get("/sommaire")
    assert response.status_code == 200
    documents = {d["id"]: d["disponible"] for d in response.json()[0]["documents"]}
    assert documents == {"personas": True, "absent": False}
    assert client.get("/sections/besoins/documents/absent").status_code == 404


def test_images_are_split_out_and_old_repo_links_become_plain_text(client):
    blocs = client.get("/sections/besoins/documents/personas").json()["blocs"]
    assert [b["type"] for b in blocs] == ["texte", "image", "texte"]
    assert blocs[1] == {"type": "image", "nom": "personae.jpg", "legende": None}
    # The old repo's relative link would 404 in the front: bold text instead. Web links stay links.
    assert "**compte-rendu**" in blocs[0]["md"] and "(https://example.org)" in blocs[0]["md"]
    # An image missing from img/ is dropped rather than shown broken
    assert "absente" not in blocs[2]["md"]


def test_files_are_served_only_from_the_sommaire(client):
    assert client.get("/fichiers/kpi.xlsx").status_code == 200
    assert client.get("/images/personae.jpg").status_code == 200
    assert client.get("/fichiers/secret.txt").status_code == 404
    assert client.get("/images/..%2F..%2Fsecret.txt").status_code == 404


def test_every_document_of_the_real_sommaire_is_present():
    cadrage = Cadrage()
    manquants = [(s["id"], d["id"]) for s in cadrage.sommaire() for d in s["documents"] + s["fichiers"]
                 if not d["disponible"]]
    assert manquants == []
    for section in cadrage.sommaire():
        for doc in section["documents"]:
            for bloc in cadrage.document(section["id"], doc["id"])["blocs"]:
                if bloc["type"] == "image":
                    assert cadrage.image(bloc["nom"]).is_file()
