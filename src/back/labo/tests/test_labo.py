"""
Le labo, sur un petit catalogue de test écrit dans un dossier temporaire (FICHE_MODULE_LABO, section 5).
Un test par risque réel.
"""

import json

import pytest
from fastapi.testclient import TestClient

from labo.app import app, get_labo
from labo.lecture import Labo

CATALOGUE = """
[[chapitre]]
id = "rag"
titre = "Répondre en citant ses sources"
origine = "perso"
figures = [ { fichier = "figure.png", titre = "Une figure" } ]

  [[chapitre.etape]]
  id = "mesure"
  synthese = "mesure.json"
  chiffres_cles = [ { cle = "hit_at_5", nom = "Bonne fiche dans le top 5", format = "pourcent" } ]
  tableaux = [ { cle = "hit_par_k", nom = "Top k" } ]

  [[chapitre.etape]]
  id = "generation"
  synthese = "jamais_calcule.json"
"""


@pytest.fixture()
def client(tmp_path):
    (tmp_path / "catalogue.toml").write_text(CATALOGUE, encoding="utf-8")
    (tmp_path / "mesure.json").write_text(json.dumps({"hit_at_5": 0.714, "hit_par_k": {"1": 0.429}}), encoding="utf-8")
    app.dependency_overrides[get_labo] = lambda: Labo(tmp_path / "catalogue.toml", racine=tmp_path)
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_a_notebook_never_run_does_not_bring_the_showcase_down(client):
    # generation.json is missing: the menu still answers, the step is only marked unavailable.
    response = client.get("/chapitres")
    assert response.status_code == 200
    etapes = {e["id"]: e["disponible"] for e in response.json()[0]["etapes"]}
    assert etapes == {"mesure": True, "generation": False}


def test_unknown_step_is_a_404(client):
    assert client.get("/chapitres/rag/etapes/inconnue").status_code == 404


def test_key_figures_come_from_the_file_written_by_the_notebook(client):
    # The only real logic of the module: normalization. Absent fields are [] or null, never missing.
    body = client.get("/chapitres/rag/etapes/mesure").json()
    assert body["chiffres_cles"] == [{"nom": "Bonne fiche dans le top 5", "valeur": 0.714, "format": "pourcent", "aide": None}]
    assert body["tableaux"] == [{"nom": "Top k", "lignes": {"1": 0.429}}]
    assert (body["choix"], body["attention"], body["objectif"]) == ([], [], None)


def test_a_figure_is_chosen_by_number_never_by_file_name(client):
    # Only an index into the catalogue: "../../.env" cannot even be written in this URL.
    assert client.get("/figures/rag/99").status_code == 404
