"""
TP 19 : tests du RAG fait main. Lancement, à la racine du dépôt :  python -m pytest rag/tests -v

Les huit premiers tests sont ceux du kit (TODO 1 à 5), adaptés au module `rag`.
Les suivants couvrent ce qu'on a ajouté : les fiches, l'index NumPy, la mesure, les contrôles
de la génération.

Ils tournent sans Ollama : le faux modèle de tests/faux_embeddings.py remplace qwen3-embedding.
Les fiches ci-dessous sont des données de test inventées, pas des produits réels.
"""

import json
import math

import pytest

from faux_embeddings import FauxEmbeddings
from rag import evaluation as E
from rag import fiches as F
from rag import generation as G
from rag import indexer as I
from rag import recherche as R
from rag.index_numpy import IndexNumpy, indices_top_k, scores_cosinus

import numpy as np

FAUX = FauxEmbeddings()

FICHES_TEST = [
    ("2000000000101", "Skyr nature", "Marque test A", "Produits laitiers", "A"),
    ("2000000000102", "Soda cola", "Marque test B", "Boissons", "E"),
    ("2000000000103", "Eau minérale gazeuse", "Marque test C", "Boissons", ""),
    ("2000000000104", "Biscuits sablés", "Marque test D", "Biscuits", "D"),
]


@pytest.fixture
def dossier_fiches(tmp_path):
    dossier = tmp_path / "fiches"
    dossier.mkdir()
    with open(dossier / "metadonnees.jsonl", "w", encoding="utf-8") as meta:
        for code, nom, marque, rayon, ns in FICHES_TEST:
            (dossier / f"{code}.txt").write_text(
                f"Produit : {nom} — {marque}\nCode-barres : {code}\nRayon : {rayon}\n"
                f"Nutri-Score : {ns or 'non renseigné'}\nSource : données de test\n", encoding="utf-8")
            meta.write(json.dumps({"id": f"fiche:{code}", "code": code, "nom": nom, "marque": marque,
                                   "rayon": rayon, "nutriscore": ns, "source": "test"}, ensure_ascii=False) + "\n")
    return dossier


@pytest.fixture
def fiches(dossier_fiches):
    return I.lire_fiches(dossier_fiches)


@pytest.fixture
def collection(tmp_path, fiches):
    col = I.collection_fiches(tmp_path / "index")
    I.indexer(fiches, col, vectoriser=FAUX.embed_documents)
    return col


def chercher(question, collection, **kwargs):
    return R.rechercher(question, collection=collection, vectoriser=FAUX.embed_documents, **kwargs)


# --- Kit, TODO 1 ---

def test_todo1_valeur_inconnue_devient_none():
    meta = {"code": " 2000000000103 ", "nom": "Eau", "marque": "", "nutriscore": None, "source": "test",
            "extrait_le": "2026-11-16"}
    assert I.metadonnees_de(meta) == {"code": "2000000000103", "nom": "Eau", "marque": None,
                                      "rayon": None, "nutriscore": None, "source": "test"}


# --- Kit, TODO 2 ---

def test_todo2_relancer_l_indexation_ne_change_pas_le_compte(fiches, collection):
    assert collection.count() == len(fiches) == 4
    I.indexer(fiches, collection, vectoriser=FAUX.embed_documents)
    assert collection.count() == 4


def test_todo2_une_fiche_modifiee_remplace_l_ancienne(fiches, collection):
    fiche = {**fiches[0], "texte": fiches[0]["texte"] + "Note : fiche corrigée\n"}
    I.indexer([fiche], collection, vectoriser=FAUX.embed_documents)
    assert collection.get(ids=[fiche["id"]])["documents"][0] == fiche["texte"]


def test_todo2_une_valeur_devenue_inconnue_disparait_de_l_index(fiches, collection):
    fiche = {**fiches[0], "metadonnees": {**fiches[0]["metadonnees"], "nutriscore": None}}
    I.indexer([fiche], collection, vectoriser=FAUX.embed_documents)
    assert "nutriscore" not in collection.get(ids=[fiche["id"]])["metadatas"][0]


# --- Kit, TODO 3 à 5 ---

def test_todo3a5_le_contrat_de_rechercher(collection):
    resultats = chercher("une boisson gazeuse", collection, k=3)
    assert len(resultats) == 3
    assert all(set(r) == {"id", "score", "texte", "metadonnees"} for r in resultats)
    assert all(r["id"].startswith("fiche:") for r in resultats)
    scores = [r["score"] for r in resultats]
    assert scores == sorted(scores, reverse=True), "le plus proche d'abord : score = 1 - distance"


def test_todo3a5_une_fiche_passee_telle_quelle_revient_en_tete(fiches, collection):
    for fiche in fiches:
        premier = chercher(fiche["texte"], collection, k=1, consigne=False)[0]
        assert premier["id"] == fiche["id"]
        assert premier["score"] > 0.99


def test_todo3a5_le_filtre_sur_le_rayon(collection):
    resultats = chercher("un produit", collection, k=5, filtres={"rayon": "Boissons"})
    assert {r["metadonnees"]["rayon"] for r in resultats} == {"Boissons"} and len(resultats) == 2


def test_fourni_question_vide_et_index_vide(tmp_path, collection):
    with pytest.raises(ValueError):
        chercher("   ", collection)
    assert chercher("skyr", I.collection_fiches(tmp_path / "vide")) == []


# --- Étape 1 : les fiches ---

def test_fiches_une_valeur_inconnue_s_ecrit_non_renseigne_jamais_zero():
    assert F.nombre_en_texte(None, "g") == "non renseigné"
    assert F.nombre_en_texte(float("nan"), "g") == "non renseigné"
    assert F.nombre_en_texte(0.0, "g") == "0 g"          # un vrai zéro reste un zéro
    assert F.nombre_en_texte(56.30, "g") == "56,3 g"


def test_fiches_nutriscore_et_marque():
    assert F.nutriscore_ou_none("e") == "E"
    assert F.nutriscore_ou_none("not-applicable") is None
    assert F.premiere_marque("Ferrero, Nutella") == "Ferrero"
    assert F.premiere_marque("unknown") is None


def test_fiches_le_texte_d_une_fiche():
    produit = {"code": "2000000000101", "product_name": "Skyr nature", "brands": "Marque test A",
               "pnns_groups_1": "Milk and dairy products", "pnns_groups_2": "Milk and yogurt",
               "nutriscore_grade": "a", "sugars_100g": 3.5, "fiber_100g": None}
    texte = F.ecrire_texte_fiche(produit)
    assert texte.startswith("Produit : Skyr nature — Marque test A\n")
    assert "Rayon : Produits laitiers" in texte
    assert "dont sucres 3,5 g" in texte and "fibres non renseigné" in texte
    assert F.metadonnees_brutes(produit)["nutriscore"] == "A"


# --- Étape 3 : l'index NumPy ---

def test_numpy_cosinus_et_top_k():
    matrice = np.array([[1.0, 0.0], [0.0, 1.0], [math.sqrt(0.5), math.sqrt(0.5)]])
    scores = scores_cosinus(matrice, np.array([1.0, 0.0]))
    assert scores.round(3).tolist() == [1.0, 0.0, 0.707]
    assert indices_top_k(scores, 2) == [0, 2]


def test_numpy_meme_contrat_que_chroma(fiches, collection):
    index = IndexNumpy.construire(fiches, vectoriser=FAUX.embed_documents)
    question = "une boisson gazeuse"
    numpy = index.rechercher(question, k=3, vectoriser=FAUX.embed_documents)
    chroma = chercher(question, collection, k=3)
    assert [r["id"] for r in numpy] == [r["id"] for r in chroma]
    assert [r["score"] for r in numpy] == pytest.approx([r["score"] for r in chroma], abs=1e-3)
    sans_nutriscore = next(r for r in numpy if r["id"] == "fiche:2000000000103")
    assert "nutriscore" not in sans_nutriscore["metadonnees"]


# --- Étape 6 : la mesure ---

def test_mesure_hit_rang_et_mrr():
    questions = [
        {"id": "Q1", "type": "produit", "question": "a", "sources_attendues": "fiche:A"},
        {"id": "Q2", "type": "comparaison", "question": "b", "sources_attendues": "fiche:D|fiche:E"},
        {"id": "Q3", "type": "hors_sujet", "question": "c", "sources_attendues": ""},
    ]
    reponses = {"a": ["fiche:C", "fiche:A"], "b": ["fiche:D", "fiche:H"]}

    def faux_rechercher(question, k):
        return [{"id": i} for i in reponses[question][:k]]

    lignes = E.mesurer(questions, faux_rechercher, k=5)
    assert [(l["id"], l["rang"], l["hit"]) for l in lignes] == [("Q1", 2, 1), ("Q2", 1, 0)]
    assert E.hit_rate(lignes) == 0.5
    assert E.mrr(lignes) == pytest.approx((1 / 2 + 1 / 1) / 2)


# --- Étape 7 : les contrôles de la génération ---

def test_generation_citations_et_chiffres():
    resultats = [{"id": "fiche:2000000000101", "texte": "Produit : Skyr\nValeurs pour 100 g : dont sucres 3,5 g"}]
    reponse = ("Le skyr contient 3,5 g de sucres [fiche:2000000000101], "
               "contre 12 g pour un autre produit [fiche:9999999999999].")
    citations = G.citations_de(reponse)
    assert citations == ["fiche:2000000000101", "fiche:9999999999999"]
    assert G.citations_inconnues(citations, resultats) == ["fiche:9999999999999"]
    assert G.chiffres_non_sources(reponse, resultats, "Sucres du skyr ?") == ["12"]


def test_generation_le_prompt_contient_les_extraits_et_la_question():
    resultats = [{"id": "fiche:1", "texte": "Produit : Skyr"}]
    messages = G.construire_messages("Sucres du skyr ?", resultats)
    assert messages[0]["role"] == "system"
    assert "[fiche:1]\nProduit : Skyr" in messages[1]["content"]
    assert messages[1]["content"].endswith("Question : Sucres du skyr ?")
