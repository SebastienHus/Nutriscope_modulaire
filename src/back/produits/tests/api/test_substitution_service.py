"""Le moteur de substitution ajusté sur le catalogue de la base (``services.substitution``).

Les requêtes passent vraiment, sur la base SQLite des tests : on vérifie que les colonnes de la base
arrivent sous les noms attendus par le moteur, et qu'un produit de la base a bien des substituts.
"""

from __future__ import annotations

from api_fakes import NUTELLA, ROWS, down_engine, make_engine
from nutriscope_api.services.substitution import build_engine, load_catalog

SPREAD = {"pnns_group_1": "Sugary snacks", "pnns_group_2": "Sweets", "energy_100g": 2100,
          "carbohydrates_100g": 50.0, "fiber_100g": 3.0, "proteins_100g": 8.0, "salt_100g": 0.1}
BETTER = "3175681105393"
ORGANIC = "3000000000031"
CATALOG_ROWS = {
    **ROWS,
    BETTER: {**SPREAD, "code": BETTER, "name": "Pâte à tartiner noisettes", "energy_kcal_100g": 500,
             "fat_100g": 28.0, "saturated_fat_100g": 4.0, "sugars_100g": 40.0,
             "nutriscore_grade": "c", "brands": "jardin bio, bio village", "labels": "en:organic,en:no-gluten"},
    ORGANIC: {**SPREAD, "code": ORGANIC, "name": "Pâte à tartiner cacao", "energy_kcal_100g": 520,
              "fat_100g": 29.0, "saturated_fat_100g": 6.0, "sugars_100g": 45.0,
              "nutriscore_grade": "d", "brands": None, "labels": None},
}


def test_load_catalog_renames_columns_and_joins_tags():
    catalog = load_catalog(make_engine(CATALOG_ROWS)).set_index("code")

    assert len(catalog) == len(CATALOG_ROWS)
    better = catalog.loc[BETTER]
    assert better["product_name"] == "Pâte à tartiner noisettes"
    assert better["pnns_groups_1"] == "Sugary snacks" and better["pnns_groups_2"] == "Sweets"
    assert better["energy-kcal_100g"] == 500 and better["saturated-fat_100g"] == 4.0
    assert better["nutriscore_grade"] == "c"
    assert set(better["brands"].split(", ")) == {"jardin bio", "bio village"}
    assert set(better["labels_tags"].split(",")) == {"en:organic", "en:no-gluten"}
    # Ni marque, ni label, ni ligne score : des manquants, pas des chaînes vides
    assert catalog["brands"].isna()[ORGANIC] and catalog["labels_tags"].isna()[ORGANIC]
    assert catalog["nutriscore_grade"].isna()[ROWS["20000001"]["code"]]


def test_build_engine_suggests_from_database_products():
    engine = build_engine(make_engine(CATALOG_ROWS))
    assert set(engine.catalog_["code"]) == set(CATALOG_ROWS)
    # Le rayon par défaut (1,5) est calibré sur le vrai catalogue : normalisées sur 5 produits seulement,
    # les distances sont bien plus grandes. Il ne sert qu'à suggest(), pas besoin de réajuster.
    engine.set_params(max_distance=10.0)

    suggestions = engine.suggest(NUTELLA, n=3)
    # Nutella est sans gluten : seul le substitut qui l'affirme aussi est proposé
    assert suggestions["code"].tolist() == [BETTER]


def test_build_engine_returns_none_when_database_is_down():
    assert build_engine(down_engine()) is None
