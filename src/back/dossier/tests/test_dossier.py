"""
Le dossier de conformité. Un test par risque réel :
- une règle qui cite un passage qui n'existe pas dans le texte officiel ;
- une coche verte sans preuve, ou qui reste verte quand sa preuve tombe ;
- une sonde contournée par une déclaration ;
- le découpage des textes officiels ;
- la page cassée par son propre contenu.
"""

import json
import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dossier import chemins, textes
from dossier.app import app, get_dossier, page_html
from dossier.conformite import (Dossier, charger_fiches, charger_parcours, entete, etat_regle, markdown_simple,
                                points_de_regle, Fiche)
from dossier.verifier import ports_compose, regrouper, sonde_expose, sonde_secrets

REGLES = tomllib.loads(chemins.REGLES.read_text(encoding="utf-8"))["regle"]
FAITS_CONNUS = {"perso", "sante", "interface", "comptes", "secrets", "reseau", "modele", "journal", "ia",
                "dialogue", "genere", "catalogue", "photos_off"}


# --- Le référentiel réel -----------------------------------------------------------------------

@pytest.mark.parametrize("regle", REGLES, ids=lambda r: r["id"])
def test_every_rule_source_exists_in_the_official_text(regle):
    for source in regle["sources"]:
        textes.passage(source)   # KeyError si le passage n'existe pas


@pytest.mark.parametrize("regle", REGLES, ids=lambda r: r["id"])
def test_every_rule_has_a_source_and_known_facts(regle):
    assert regle["sources"] or regle.get("lien"), "une règle sans texte ni lien n'a pas d'origine"
    assert set(regle["si"]) <= FAITS_CONNUS


def test_every_point_a_rule_comes_from_is_explained_in_plain_words():
    # Les liens des cartes mènent à l'explication en clair : elle doit exister, sinon le lien mène au vide
    explications = Dossier().explications()
    for regle in REGLES:
        for point in points_de_regle(regle):
            assert point in explications, f"{regle['id']} : pas d'explication en clair pour {point}"
            assert explications[point].sections.get("phrase"), f"{point} : il manque « En une phrase »"


def test_every_explanation_targets_a_real_passage():
    for e in Dossier().explications().values():
        assert e.texte in textes.TEXTES, e.chemin
        if e.article is not None and textes.TEXTES[e.texte]["format"] != "lien":
            assert e.article in textes.charger(e.texte)["articles"], e.chemin


def test_every_declaration_uses_known_facts_and_rules():
    ids = {r["id"] for r in REGLES}
    for fichier in chemins.MODULES.glob("*/conformite.toml"):
        declaration = tomllib.loads(fichier.read_text(encoding="utf-8"))
        assert set(declaration.get("faits", [])) <= FAITS_CONNUS, fichier
        for constat in declaration.get("constat", []):
            assert constat["regle"] in ids and constat["etat"] in ("ko", "todo"), fichier


def test_every_measure_sheet_cites_a_rule_and_existing_proofs():
    ids = {r["id"] for r in REGLES}
    fiches = charger_fiches()
    assert fiches
    for fiche in fiches:
        assert fiche.regle in ids, fiche.chemin
        assert fiche.preuves, f"{fiche.chemin} : une fiche sans preuve ne prouve rien"
        for preuve in fiche.preuves + fiche.liees:
            chemin = chemins.MODULES / fiche.module / preuve["ref"].split("::")[0]
            assert chemin.exists(), f"{fiche.chemin} cite {preuve['ref']}, introuvable"


def test_measure_sheet_ids_are_unique():
    ids = [f.id for f in charger_fiches()]
    assert len(ids) == len(set(ids))


# --- Le découpage des textes officiels ---------------------------------------------------------

XHTML = """<html><body>
<div class="eli-subdivision" id="art_9">
 <p class="oj-ti-art">Article 9</p>
 <div class="eli-title" id="art_9.tit_1"><p class="oj-sti-art">Traitement de données particulières</p></div>
 <div id="009.001"><p class="oj-normal">1.   Le traitement des données concernant la santé est interdit.<span class="oj-super oj-note-tag">(1)</span></p></div>
 <div id="009.002"><p class="oj-normal">2.   Le paragraphe 1 ne s'applique pas si :</p>
  <table><tr><td><p class="oj-normal">a)</p></td><td><p class="oj-normal">la personne a donné son consentement explicite;</p></td></tr></table>
 </div>
</div>
<div class="eli-subdivision" id="art_4">
 <p class="oj-ti-art">Article 4</p>
 <div class="eli-title"><p class="oj-sti-art">Définitions</p></div>
 <p class="oj-normal">Aux fins du présent règlement, on entend par:</p>
 <table><tr><td><p class="oj-normal">15)</p></td><td><p class="oj-normal">«données concernant la santé», les données…</p></td></tr></table>
</div>
<div id="rct_35"><p class="oj-normal">(35)</p><p class="oj-normal">Les données concernant la santé…</p></div>
</body></html>"""


def test_official_text_is_cut_by_article_paragraph_and_point():
    document = textes.decouper(XHTML, "rgpd")
    art9 = document["articles"]["9"]
    assert art9["titre"] == "Traitement de données particulières"
    assert [p["id"] for p in art9["paragraphes"]] == ["9.1", "9.2"]
    assert art9["paragraphes"][0]["texte"] == "Le traitement des données concernant la santé est interdit."  # numéro et note retirés
    assert art9["paragraphes"][1]["points"][0] == {"id": "9.2.a", "etiquette": "a)",
                                                  "texte": "la personne a donné son consentement explicite;"}
    assert document["articles"]["4"]["paragraphes"][0]["points"][0]["id"] == "4.15"   # article sans paragraphe
    assert document["considerants"]["35"].startswith("Les données concernant la santé")


PAGE_CNIL = """<html><body><div class="ctn-gen-texte-wysiswyg">
<h2>Titre II : Traitements relevant du RGPD</h2>
<h3>Chapitre I<sup>er</sup> : Dispositions générales</h3>
<h6><strong>Article 45</strong></h6>
<p>Un mineur peut consentir seul à compter de l'âge de quinze ans.</p>
<p>Avant quinze ans, le consentement est donné conjointement :</p>
<ol><li>par le mineur ;</li><li>par le titulaire de l'autorité parentale.</li></ol>
<hr><h6><strong>Article 1<sup>er</sup></strong></h6><p>L'informatique doit être au service de chaque citoyen.</p>
</div></body></html>"""


def test_the_french_law_is_cut_by_article_paragraph_and_enumeration():
    articles = textes.decouper_loi(PAGE_CNIL)["articles"]
    art45 = articles["45"]
    assert art45["titre"] == "Chapitre Ier : Dispositions générales"
    assert [p["id"] for p in art45["paragraphes"]] == ["45.1", "45.2"]
    assert [q["id"] for q in art45["paragraphes"][1]["points"]] == ["45.2.1", "45.2.2"]
    assert "1" in articles   # « Article 1er »


def test_the_accessibility_criteria_become_theme_criterion_test():
    brut = json.dumps({"topics": [{"topic": "Formulaires", "number": 11, "criteria": [{"criterium": {
        "number": 1, "title": "Chaque [champ](#champ) a-t-il une étiquette ?",
        "tests": {"1": ["Le champ `<input>` a-t-il une étiquette ?"]}}}]}]})
    art = textes.decouper_rgaa(brut)["articles"]["11"]
    assert art["titre"] == "Formulaires"
    assert art["paragraphes"][0]["id"] == "11.1" and art["paragraphes"][0]["texte"] == "Chaque champ a-t-il une étiquette ?"
    assert art["paragraphes"][0]["points"][0]["id"] == "11.1.1"


# --- Le calcul des états, sur un petit projet écrit dans un dossier temporaire -----------------

REGLES_TEST = """
[[regle]]
id = "min"
volet = "rgpd"
titre = "Garder le minimum"
question = "q"
attendu = "a"
sources = []
si = ["perso"]
non = "Aucune donnée personnelle"

[[regle]]
id = "secrets"
volet = "rgpd"
titre = "Secrets hors de git"
question = "q"
attendu = "a"
sources = []
si = ["secrets"]
non = "Aucun secret"

[[regle]]
id = "transfert"
volet = "rgpd"
titre = "Transfert hors UE"
question = "q"
attendu = "a"
sources = []
si = ["modele"]
mode = "distant"
non = "N'envoie rien"
non_local = "Modèle local"
"""

FICHE = """+++
id = "MES-900"
titre = "Le journal ne garde pas la question"
regle = "min"
valide_par = "test"
valide_le = 2026-12-01
preuves = [
  { type = "test", ref = "tests/test_journal.py::test_sans_question", montre = "le texte n'est jamais écrit" },
  { type = "code", ref = "journal.py", montre = "les champs écrits" },
]
+++

## Le risque

Garder des données de **santé**.
"""


@pytest.fixture()
def projet(tmp_path, monkeypatch):
    modules = tmp_path / "src" / "back"
    module = modules / "assistant"
    (module / "docs" / "conformite").mkdir(parents=True)
    (module / "tests").mkdir()
    (module / "module.toml").write_text('[module]\nname = "assistant"\nsummary = "L\'assistant"\n', encoding="utf-8")
    (module / "conformite.toml").write_text('faits = ["perso", "secrets", "modele"]\n', encoding="utf-8")
    (module / "journal.py").write_text("# code\n", encoding="utf-8")
    (module / "tests" / "test_journal.py").write_text("def test_sans_question():\n    pass\n", encoding="utf-8")
    (module / "docs" / "conformite" / "MES-900.md").write_text(FICHE, encoding="utf-8")
    (tmp_path / "regles.toml").write_text(REGLES_TEST, encoding="utf-8")
    (tmp_path / "carte.toml").write_text('[[noeud]]\nid = "assistant"\nposition = [0, 0, 10, 10]\n', encoding="utf-8")
    monkeypatch.setattr(chemins, "RACINE", tmp_path)
    return Dossier(modules=modules, carte=tmp_path / "carte.toml", regles_toml=tmp_path / "regles.toml",
                   rapport_json=tmp_path / "rapport.json")


def ecrire_rapport(projet: Dossier, tests: dict, fichiers: dict | None = None, sondes: dict | None = None):
    projet.rapport_json.write_text(json.dumps({"date": "2026-12-08T10:00:00+00:00", "commit": "abc1234",
                                               "tests": tests, "fichiers": fichiers or {}, "sondes": sondes or {}}),
                                   encoding="utf-8")


def etat(projet: Dossier, regle: str, mode: str = "local") -> dict:
    return next(e for e in projet.etats(mode)[2]["assistant"] if e["regle"] == regle)


TEST_ID = "src/back/assistant/tests/test_journal.py::test_sans_question"


def test_a_measure_sheet_is_green_with_a_strong_proof_once_its_test_passes(projet):
    ecrire_rapport(projet, {TEST_ID: "passe"})
    e = etat(projet, "min")
    assert e["etat"] == "ok" and e["fiche"] == "MES-900" and e["force"] == "forte"


def test_the_check_drops_when_a_cited_test_fails_or_disappears(projet):
    for issue in ("echec", "absent"):
        ecrire_rapport(projet, {TEST_ID: issue})
        e = etat(projet, "min")
        assert e["etat"] == "ko" and "test_sans_question" in e["texte"]


def test_before_any_verification_only_the_code_counts_so_the_proof_is_weak(projet):
    e = etat(projet, "min")
    assert e["etat"] == "ok" and e["force"] == "faible"
    assert next(p for p in e["preuves"] if p["type"] == "test")["statut"] == "non_verifie"


def test_a_proof_file_changed_after_validation_must_be_rechecked(projet):
    ecrire_rapport(projet, {TEST_ID: "passe"}, {"src/back/assistant/journal.py": {"modifie_le": "2026-12-05",
                                                                                 "non_commite": False}})
    assert etat(projet, "min")["a_reverifier"] is True


def test_no_green_without_a_measure_sheet_or_a_probe(projet):
    e = etat(projet, "secrets")
    assert e["etat"] == "todo"


def test_a_failing_probe_wins_over_everything(projet):
    ecrire_rapport(projet, {}, sondes={"secrets": {"nom": "git ls-files", "etat": "ko", "detail": "secrets/x suivi"}})
    e = etat(projet, "secrets")
    assert e["etat"] == "ko" and e["preuves"][0]["type"] == "sonde"


def test_a_passing_probe_is_a_strong_proof(projet):
    ecrire_rapport(projet, {}, sondes={"secrets": {"nom": "git ls-files", "etat": "ok", "detail": "aucun"}})
    assert etat(projet, "secrets")["force"] == "forte"


def test_some_rules_only_apply_when_models_run_at_a_provider(projet):
    local, distant = etat(projet, "transfert", "local"), etat(projet, "transfert", "distant")
    assert local["etat"] == "na" and local["texte"] == "Modèle local"
    assert distant["etat"] == "todo"


def test_a_rule_without_its_facts_is_greyed_with_its_reason():
    regle = {"id": "sante", "si": ["sante"], "non": "Pas de texte libre"}
    e = etat_regle(regle, {"id": "score", "faits": ["ia"]}, "local", {}, None)
    assert e == {**e, "etat": "na", "texte": "Pas de texte libre"}


# --- Fichiers écrits à la main ------------------------------------------------------------------

def test_front_matter_and_simple_markdown():
    meta, corps = entete('+++\nid = "MES-1"\n+++\n\n## Titre\n\nTexte')
    assert meta == {"id": "MES-1"} and corps.startswith("## Titre")
    assert markdown_simple("Un **gras** et `code`\n\n- un\n- deux") == \
        "<p>Un <b>gras</b> et <code>code</code></p><ul><li>un</li><li>deux</li></ul>"
    assert markdown_simple("<script>") == "<p>&lt;script&gt;</p>"


# --- Vérificateur : les parties sans réseau ni git ----------------------------------------------

def test_one_failing_parametrized_case_fails_the_whole_test():
    assert regrouper({"f.py::t[a]": "passe", "f.py::t[b]": "echec", "f.py::u": "passe"}) == \
        {"f.py::t": "echec", "f.py::u": "passe"}
    assert regrouper({"f.py::t[a]": "echec", "f.py::t[b]": "passe"}) == {"f.py::t": "echec"}


def test_secret_probe_ignores_examples():
    assert sonde_secrets(["src/front/.streamlit/secrets.toml.example", "README.md"])["etat"] == "ok"
    assert sonde_secrets(["secrets/db_password.txt"])["etat"] == "ko"
    assert sonde_secrets([".env"])["etat"] == "ko"


COMPOSE = """
name: test
services:
  db:
    image: postgres
    ports:
      - "127.0.0.1:5433:5432"     # joignable depuis la machine seulement
  api:
    ports:
      - "8000:8000"
volumes:
  pgdata:
"""


def test_exposure_probe_reads_published_ports():
    assert ports_compose(COMPOSE) == {"db": ["127.0.0.1:5433:5432"], "api": ["8000:8000"]}
    resultat = sonde_expose(COMPOSE, ["db", "api", "absent"])
    assert [resultat[s]["etat"] for s in ("db", "api", "absent")] == ["ok", "ko", "ko"]


# --- Le service ----------------------------------------------------------------------------------

@pytest.fixture()
def client(projet):
    app.dependency_overrides[get_dossier] = lambda: projet
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_conformity_route_gives_states_per_component(client):
    r = client.get("/conformite", params={"mode": "distant"})
    assert r.status_code == 200
    assert {e["regle"] for e in r.json()["etats"]["assistant"]} == {"min", "secrets", "transfert"}


def test_relaunching_the_checks_is_off_unless_explicitly_enabled(client, monkeypatch):
    monkeypatch.delenv("DOSSIER_VERIFICATION", raising=False)
    assert client.post("/verification").status_code == 403
    assert client.get("/verification").json()["activee"] is False


def test_unknown_article_or_sheet_is_404(client):
    assert client.get("/textes/rgpd/articles/999").status_code == 404
    assert client.get("/fiches/MES-000").status_code == 404


def test_page_data_cannot_close_the_script_tag():
    html = page_html({"texte": "</script><script>alert(1)</script>"})
    assert "</script><script>alert(1)" not in html and "<\\/script>" in html


def test_the_real_page_is_built_from_the_real_project():
    donnees = Dossier().page()
    assert {"produits", "front", "gateway"} <= {n["id"] for n in donnees["noeuds"]}
    onglets = {t["cle"]: t for t in donnees["referentiel"]}
    assert list(onglets) == ["rgpd", "aiact", "loi78", "rgaa", "licences"]
    rgpd9 = next(p for p in onglets["rgpd"]["points"] if p["numero"] == "9")
    assert rgpd9["clair"]["phrase"] and "sante" in rgpd9["cite_par"] and "9.2.a" in rgpd9["passages"]
    assert len(onglets["rgpd"]["officiel"]) == 99       # le texte officiel complet, pas seulement les articles cités
    html = page_html(donnees)
    assert "/*__DONNEES__*/" not in html


# --- Les parcours de l'utilisateur --------------------------------------------------------------

def test_real_journeys_follow_the_map():
    parcours = {p["id"]: p for p in charger_parcours()}
    assert {"question", "produit", "scanner"} <= set(parcours)
    # La recherche de produit ne transporte rien sur la personne et ne passe par aucun modèle
    assert all(e["donnees"] == "tech" and e["vers"] != "MODELE" for e in parcours["produit"]["etapes"])


def test_journey_step_off_the_map_is_refused(tmp_path):
    carte = tmp_path / "carte.toml"
    carte.write_text("""
[[noeud]]
id = "a"
[[noeud]]
id = "b"
[[noeud]]
id = "c"
[[lien]]
de = "a"
vers = "b"
donnees = "tech"
[[parcours]]
id = "p"
[[parcours.etape]]
de = "b"
vers = "a"
donnees = "tech"
montre = "retour sur le lien a-b : permis"
[[parcours.etape]]
de = "a"
vers = "c"
donnees = "tech"
montre = "aucun lien a-c"
""", encoding="utf-8")
    with pytest.raises(ValueError, match="étape 2 : aucun lien a – c"):
        charger_parcours(carte)


# --- Le plan du projet ---------------------------------------------------------------------------

from dossier import projet as plan  # noqa: E402  (« projet » est déjà une fixture)

T = lambda id, duree, apres=(), qui="a": {"id": id, "duree": duree, "apres": list(apres), "qui": qui}  # noqa: E731


def test_critical_path_and_slack():
    # a(2) → c(3) et b(1) → c : b a une marge de 1, a et c sont critiques
    cpm = plan.chemin_critique([T("a", 2), T("b", 1), T("c", 3, ["a", "b"])])
    assert cpm["duree"] == 5 and cpm["critiques"] == ["a", "c"]
    assert cpm["dates"]["b"] == {"plus_tot": 0, "plus_tard": 1, "marge": 1, "critique": False}


def test_alone_everything_is_in_a_row_and_a_team_task_waits_for_everyone():
    taches = [T("x", 2, qui="a"), T("y", 3, qui="b"), T("z", 1, ["x"], qui="equipe")]
    marges = {i: d["marge"] for i, d in plan.chemin_critique(taches)["dates"].items()}
    assert max(p["fin"] for p in plan.planning(taches, [plan.SEUL], marges)) == 6
    equipe = {p["id"]: p for p in plan.planning(taches, ["a", "b"], marges)}
    assert equipe["x"]["debut"] == equipe["y"]["debut"] == 0
    assert equipe["z"]["debut"] == 3   # z ne dépend que de x, mais occupe aussi b, pris par y jusqu'à 3


def test_a_dependency_loop_is_refused():
    with pytest.raises(ValueError, match="boucle"):
        plan.ordre_topologique([T("a", 1, ["b"]), T("b", 1, ["a"])])


def test_the_real_plan():
    p = plan.page()
    seul, equipe = (s["duree"] for s in p["scenarios"])
    # Seul : la somme des tâches. En équipe : plus court, jamais sous le chemin critique.
    assert seul == sum(t["duree"] for t in p["taches"])
    assert p["duree_minimale"] <= equipe < seul
    # Le cadrage et la livraison restent à la suite, quelle que soit l'équipe
    assert {"besoin", "perimetre", "contrats", "integration", "recette"} <= set(p["chemin_critique"])


def test_project_route(client):
    assert client.get("/projet").json()["scenarios"][1]["id"] == "equipe"
