"""
Tests du front : seulement ce qui peut vraiment casser.

1. La règle d'architecture du TP 24 : le front n'importe rien du back (ni base, ni modèle).
2. `appeler` choisit le bon écran d'après le statut (501, partiel, panne), sans routeur réel :
   httpx.MockTransport joue le routeur.
3. Les pages s'exécutent sans erreur quand le routeur est injoignable (AppTest) : pas d'écran blanc.

Lancement, depuis la racine du dépôt :  .venv/Scripts/python -m pytest src/front/tests -q
"""

import ast
import sys
from pathlib import Path

import httpx
import pytest

FRONT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FRONT))

import passerelle  # noqa: E402

INTERDITS = {"duckdb", "sqlalchemy", "psycopg", "chromadb", "openai", "sklearn", "tensorflow",
             "gateway", "chat", "rag", "produits", "scanner", "labo", "dossier", "cadrage", "nutriscope"}


def test_le_front_n_importe_rien_du_back():
    for fichier in FRONT.rglob("*.py"):
        if "tests" in fichier.parts:
            continue
        for noeud in ast.walk(ast.parse(fichier.read_text(encoding="utf-8"))):
            if isinstance(noeud, ast.Import):
                noms = [a.name for a in noeud.names]
            elif isinstance(noeud, ast.ImportFrom):
                noms = [noeud.module or ""]
            else:
                continue
            for nom in noms:
                assert nom.split(".")[0] not in INTERDITS, f"{fichier.name} importe {nom}"


@pytest.fixture
def routeur(monkeypatch):
    """Remplace le réseau par une fonction qui joue le routeur."""
    def installer(repondre):
        vrai_client = httpx.Client
        monkeypatch.setattr(passerelle.httpx, "Client",
                            lambda **kw: vrai_client(transport=httpx.MockTransport(repondre)))
    return installer


def test_501_donne_l_ecran_pas_encore_implemente(routeur):
    routeur(lambda req: httpx.Response(501, json={"detail": "Prédire le Nutri-Score", "code": "not_implemented",
                                                  "module": "score"}))
    r = passerelle.appeler("POST", "/api/score/predictions")
    assert not r.ok and r.pas_encore and r.detail == "Prédire le Nutri-Score"


def test_reponse_partielle_retrouve_ce_qui_manque(routeur, monkeypatch):
    monkeypatch.setattr(passerelle, "modules", lambda: {"produits": {"partial": {
        "GET /api/v1/products/{code}/score": "Un produit sans Nutri-Score n'est pas encore prédit"}}})
    routeur(lambda req: httpx.Response(200, json={"nutriscore": "E"},
                                       headers={"X-Module": "produits", "X-Implementation": "partial"}))
    r = passerelle.appeler("GET", "/api/produits/api/v1/products/3017620422003/score")
    assert r.ok and r.partiel == "Un produit sans Nutri-Score n'est pas encore prédit"


def test_routeur_injoignable_ne_leve_pas_d_exception(monkeypatch):
    monkeypatch.setattr(passerelle, "GATEWAY_URL", "http://127.0.0.1:9")   # port fermé
    r = passerelle.appeler("GET", "/api/health")
    assert r.statut == 0 and r.code == "unreachable"


def test_mode_dev_invisible_sans_compte_admin(monkeypatch):
    """Le panneau dev ne s'affiche que pour un admin connecté, même si la clé mode_dev traîne."""
    import comptes
    import ui
    etat = {"mode_dev": True}
    monkeypatch.setattr(ui.st, "session_state", etat)
    monkeypatch.setattr(comptes.st, "session_state", etat)
    assert not ui.mode_dev()
    etat[comptes.CLE] = {"login": "u", "nom": "U", "role": "utilisateur"}
    assert not ui.mode_dev()
    etat[comptes.CLE]["role"] = "admin"
    assert ui.mode_dev()


@pytest.mark.parametrize("page", ["views/accueil.py", "views/produit.py", "views/scanner.py", "views/conformite.py",
                                  "views/projet.py"])
def test_les_pages_s_affichent_sans_routeur(page, monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("GATEWAY_URL", "http://127.0.0.1:9")
    app = AppTest.from_file(str(FRONT / page), default_timeout=30).run()
    assert not app.exception
