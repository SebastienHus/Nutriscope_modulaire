"""
TP 21 (A) : cahier des charges du plugin ``substituer`` (src/nutriscope/tools/substitutes.py).

Petit catalogue synthétique (même fabrique que tests/test_substitution.py), codes-barres à 13 chiffres.
"""

import json

import pandas as pd
import pytest

from nutriscope.catalog import InMemoryCatalog
from nutriscope.substitution import SubstitutionEngine
from nutriscope.tools import ToolContext, ToolRegistry
from nutriscope.tools.substitutes import SubstituteTool, create_tool, load_engine, to_substitute
from test_substitution import JUICE, row

TARGET = "3000000000100"       # biscuit noté E : celui qu'on veut remplacer
CLOSE_C = "3000000000200"      # vegan
BEST_A = "3000000000300"
ORGANIC_B = "3000000000400"    # bio et vegan, sans marque
BEER = "3000000000500"


@pytest.fixture(scope="module")
def engine() -> SubstitutionEngine:
    rows = [
        row(TARGET, "e"),
        row(CLOSE_C, "c", labels="en:vegan", sugars_100g=26.0),
        row(BEST_A, "a", sugars_100g=22.0),
        row(ORGANIC_B, "b", brand=None, labels="en:organic,en:eu-organic,en:vegan", sugars_100g=24.0),
        row(BEER, "c", aisle="Alcoholic beverages", group="Alcoholic beverages", **JUICE),
    ]
    rows += [row(f"31000000000{i:02d}", "c", aisle="Beverages", group="Fruit juices",
                 **{**JUICE, "sugars_100g": 8.0 + i / 10}) for i in range(10)]
    return SubstitutionEngine(max_distance=1.5).fit(pd.DataFrame(rows))


@pytest.fixture
def tool(engine) -> SubstituteTool:
    return SubstituteTool(engine)


# --- A.5 : branchement --------------------------------------------------------

def test_no_engine_no_tool():
    assert create_tool(ToolContext()) is None


def test_registry_offers_the_tool_when_the_engine_is_there(engine):
    registry = ToolRegistry.discover(ToolContext(extra={"substitution": engine}))
    assert "substituer" in registry.names


# --- A.1 : validation ---------------------------------------------------------

@pytest.mark.parametrize("raw", [
    "{}",                                          # code obligatoire
    '{"code": "nutella"}',                         # pas des chiffres
    '{"code": "123"}',                             # trop court
    '{"code": "3000000000100", "rayon": "x"}',     # argument inconnu
    '{"code": "3000000000100", "limite": 0}',
    '{"code": "3000000000100", "limite": 9}',
    '{"code": "3000000000100", "limite": true}',   # True est un int en Python
    '{"code": "3000000000100", "bio": true}',      # ancien argument : remplacé par labels
    '{"code": "3000000000100", "labels": "organic"}',          # pas une liste
    '{"code": "3000000000100", "labels": ["bio"]}',            # nom inconnu (le nom est "organic")
    '{"code": "3000000000100", "labels": [1]}',
])
def test_invalid_arguments_become_an_error(tool, raw):
    assert set(tool(raw)) == {"erreur"}


def test_valid_arguments_are_normalized(tool):
    assert tool.validate({"code": "3000-0000 00100"}) == {"code": TARGET, "limite": 3, "labels": []}
    assert tool.validate({"code": TARGET, "labels": ["vegan", "organic", "vegan"]})["labels"] == ["vegan", "organic"]


def test_unknown_label_error_lists_the_accepted_names(tool):
    assert "organic" in tool({"code": TARGET, "labels": ["bio"]})["erreur"]


def test_schema_enum_comes_from_the_engine():
    from nutriscope.substitution import LABELS
    assert SubstituteTool.parameters["properties"]["labels"]["items"]["enum"] == list(LABELS)


# --- A.2 / A.3 : exécution ----------------------------------------------------

def test_better_products_best_grade_first(tool):
    result = tool({"code": TARGET})
    assert result["statut"] == "ok" and result["produit"] == TARGET
    assert result["substituts"][0]["code"] == BEST_A
    assert {s["code"] for s in result["substituts"]} == {BEST_A, ORGANIC_B, CLOSE_C}
    assert set(result["substituts"][0]) == {"code", "nom", "marque", "nutriscore", "labels", "nutriments"}


def test_limit_is_respected(tool):
    assert len(tool({"code": TARGET, "limite": 1})["substituts"]) == 1


def test_organic_keeps_only_organic_products(tool):
    result = tool({"code": TARGET, "labels": ["organic"]})
    assert [s["code"] for s in result["substituts"]] == [ORGANIC_B]


def test_vegan_keeps_vegan_products_best_grade_first(tool):
    result = tool({"code": TARGET, "labels": ["vegan"]})
    assert [s["code"] for s in result["substituts"]] == [ORGANIC_B, CLOSE_C]


def test_several_labels_are_all_required(tool):
    result = tool({"code": TARGET, "labels": ["organic", "vegan"]})
    assert [s["code"] for s in result["substituts"]] == [ORGANIC_B]     # ET, pas OU


def test_label_nobody_has_gives_aucun(tool):
    assert tool({"code": TARGET, "labels": ["halal"]})["statut"] == "aucun"


def test_missing_values_are_null_and_the_result_is_valid_json(tool):
    result = tool({"code": TARGET, "labels": ["organic"]})
    assert result["substituts"][0]["marque"] is None
    json.loads(json.dumps(result, allow_nan=False))        # NaN interdit : lève ValueError sinon


def test_already_best_gives_aucun(tool):
    assert tool({"code": BEST_A}) == {"statut": "aucun", "produit": BEST_A, "substituts": []}


def test_unknown_code_gives_introuvable(tool):
    result = tool({"code": "3999999999999"})
    assert result["statut"] == "introuvable" and result["substituts"] == []


def test_alcohol_is_not_substitutable_with_a_reason(tool):
    result = tool({"code": BEER})
    assert result["statut"] == "non_substituable" and result["raison"]


def test_to_substitute_on_one_row():
    line = pd.Series({"code": "1", "product_name": "Biscuit", "brands": float("nan"),
                      "nutriscore_grade": "b", "labels": ""})
    assert to_substitute(line) == {"code": "1", "nom": "Biscuit", "marque": None, "nutriscore": "B", "labels": None,
                                  "nutriments": None}


# --- A.4 : chargement ---------------------------------------------------------

def test_missing_catalog_file_gives_no_engine(tmp_path):
    assert load_engine(tmp_path / "absent.csv") is None


def test_engine_loaded_from_csv_keeps_leading_zeros(tmp_path):
    path = tmp_path / "catalogue.csv"
    rows = [row("0300000000100", "e"), row("0300000000300", "a", sugars_100g=22.0)]
    rows += [row(f"31000000000{i:02d}", "c", aisle="Beverages", group="Fruit juices",
                 **{**JUICE, "sugars_100g": 8.0 + i / 10}) for i in range(10)]
    pd.DataFrame(rows).to_csv(path, index=False)
    loaded = load_engine(path)
    assert loaded is not None
    assert loaded.suggest("0300000000100")["code"].tolist() == ["0300000000300"]


# --- Nutriments : même fiche que chercher_produit -----------------------------

def test_substitutes_carry_the_chercher_produit_nutrients(engine):
    catalog = InMemoryCatalog([{"code": BEST_A, "name": "Biscuit A", "nutriscore_grade": "a",
                                "energy_kcal_100g": 400, "sugars_100g": 22.0, "fiber_100g": None}])
    tool = create_tool(ToolContext(catalog=catalog, extra={"substitution": engine}))
    result = tool({"code": TARGET})
    by_code = {s["code"]: s for s in result["substituts"]}
    assert by_code[BEST_A]["nutriscore"] == "A"
    assert by_code[BEST_A]["nutriments"]["sucres"] == 22.0
    assert by_code[BEST_A]["nutriments"]["fibres"] is None          # non renseigné, jamais 0
    assert by_code[CLOSE_C]["nutriments"] is None                    # pas de fiche dans le catalogue
    json.loads(json.dumps(result, allow_nan=False))
