"""Tests des scripts du corpus du RAG : fiches produits et extraction du texte (sans réseau)."""

import json

import pandas as pd

from nutriscope.corpus import scraping, sheets


def product(**overrides) -> pd.Series:
    row = {
        "code": "0012345678905", "product_name": "Le Goût Primeur", "brands": "Savencia, St Moret",
        "generic_name": "Fromage frais aux fines herbes",
        "labels_tags": "en:organic,en:nutriscore,en:nutriscore-grade-d,en:fr-bio-01,en:no-palm-oil",
        "pnns_groups_1": "Milk and dairy products", "pnns_groups_2": "Cheese",
        "nutriscore_grade": "d", "nutriscore_score": 14.0, "sugars_100g": 3.0,
        "ingredients_text": "Lait, crème, sel, fines herbes",
    }
    row.update(overrides)
    return pd.Series(row)


def test_sheet_is_text_only():
    text = sheets.product_to_sheet(product())
    assert text.splitlines() == [
        "Produit : Le Goût Primeur",
        "Dénomination : Fromage frais aux fines herbes",
        "Marques : Savencia, St Moret",
        "Labels : bio, sans huile de palme",          # Nutri-Score et code de certificateur écartés
        "Rayon : Cheese",
        "Code-barres : 0012345678905",
        "Source : Open Food Facts (licence ODbL)",
    ]
    # ni chiffres, ni ingrédients, ni date d'export : ADR 0009
    assert not any(word in text for word in ("Nutri-Score", "14", "sucres", "Lait", "export"))


def test_missing_lines_are_omitted_and_tags_are_readable():
    row = product(generic_name=None, brands=None, brands_tags="xx:trader-joe-s,ferrero", labels_tags=None,
                  pnns_groups_2="unknown", pnns_groups_1="unknown")
    assert sheets.product_to_sheet(row).splitlines() == [
        "Produit : Le Goût Primeur", "Marques : trader joe s, ferrero", "Rayon : non renseigné",
        "Code-barres : 0012345678905", "Source : Open Food Facts (licence ODbL)"]


def test_write_sheets_and_metadata(tmp_path):
    df = pd.DataFrame([product(), product(code="3017620422003", generic_name=None)])
    (tmp_path / "stale.txt").write_text("old")
    assert sheets.write_sheets(df, tmp_path) == 2
    assert not (tmp_path / "stale.txt").exists()
    assert (tmp_path / "3017620422003.txt").read_text(encoding="utf-8").startswith("Produit :")
    lines = (tmp_path / sheets.METADATA_FILE).read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[0]) == {
        "code": "0012345678905", "name": "Le Goût Primeur", "generic_name": "Fromage frais aux fines herbes",
        "brand": "Savencia", "brands": "Savencia, St Moret", "labels": "bio, sans huile de palme",
        "section": "Cheese", "pnns_group_1": "Milk and dairy products", "pnns_group_2": "Cheese",
        "source": "Open Food Facts (licence ODbL)"}
    assert json.loads(lines[1])["generic_name"] is None


def test_read_catalogue_accepts_pipeline_parquet(tmp_path):
    path = tmp_path / "products_clean_20261116.parquet"
    pd.DataFrame([product(code="0012345678905")]).to_parquet(path)
    df = sheets.read_catalogue(path)
    assert df.loc[0, "code"] == "0012345678905" and df.loc[0, "generic_name"] == "Fromage frais aux fines herbes"
    assert "sugars_100g" not in df.columns and "ingredients_text" not in df.columns


HTML = """<html><head><meta property="article:modified_time" content="2026-10-01T16:58:43+02:00"></head>
<body><header><nav>Accueil | Menu</nav></header>
<main><div class="breadcrumb">Accueil &gt; Nutrition</div>
<h1>Le Nutri-Score</h1><p>Mis à jour le 19 mars 2026</p>
<p>Le Nutri-Score   classe les aliments<br>de A à E.</p>
<ul><li>Fibres</li><li>Protéines</li></ul>
<script>track()</script><div class="share-buttons">Partager</div></main>
<footer>Mentions légales</footer></body></html>"""


def test_html_main_text_drops_navigation_and_scripts():
    text = scraping.html_main_text(HTML)
    assert text.splitlines()[0] == "Le Nutri-Score"
    assert "Le Nutri-Score classe les aliments" in text
    assert "Fibres\nProtéines" in text
    for noise in ("Menu", "Accueil", "track()", "Partager", "Mentions légales"):
        assert noise not in text


def test_updated_date_prefers_visible_mention():
    assert scraping.html_updated_date(HTML) == "2026-03-19"
    assert scraping.html_updated_date(HTML.replace("Mis à jour le 19 mars 2026", "")) == "2026-10-01"
    assert scraping.parse_french_date("1er août 2025") == "2025-08-01"
    assert scraping.parse_french_date("18/03/2025") == "2025-03-18"


def test_excluded_and_unverified_sources_are_skipped():
    ids = {source.id for source in scraping.select_sources(None, include_unverified=False)}
    assert ids == {"viepub-ns"}
    ids = {source.id for source in scraping.select_sources(None, include_unverified=True)}
    assert "hcsp-2017" not in ids and "pnns-adultes" in ids
