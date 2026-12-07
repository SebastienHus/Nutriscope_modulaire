"""
Tests pytest de l'assistant — TP 18.

Sans modèle ni réseau : le catalogue est un petit Parquet synthétique (permis pour les
tests, jamais pour la démonstration) et le modèle est remplacé par un faux client qui
rejoue des réponses écrites à l'avance. On vérifie :
- le contrat de `chercher_produit` (statuts, fiche, null jamais 0, code prioritaire) ;
- le refus des arguments invalides, sans exception ;
- les garde-fous (filtre médical, chiffres non sourcés) ;
- la boucle : bornée, refus médical rédigé sans outil (et son repli), outil inconnu non exécuté.
"""

import json
from types import SimpleNamespace

import numpy as np
import openai
import pandas as pd
import pytest

from nutriscope.assistant.agent import MAX_CALLS_PER_ROUND, MAX_TOOL_ROUNDS, Assistant
from nutriscope.assistant.catalog import NUTRIENTS, Catalog
from nutriscope.assistant.config import LLMConfig
from nutriscope.assistant.guardrails import MEDICAL_CASES, MEDICAL_REFUSALS, check_question, unsourced_numbers
from nutriscope.assistant.tools import execute_tool, parse_arguments, search_product


def product(code, name, grade, **values):
    nutrients = {"energy-kcal_100g": 500.0, "fat_100g": 30.0, "saturated-fat_100g": 10.0,
                 "sugars_100g": 50.0, "salt_100g": 0.1, "fiber_100g": 2.0, "proteins_100g": 6.0}
    return {"code": code, "product_name": name, "nutriscore_grade": grade, "brands": "marque",
            "pnns_groups_1": "Sugary snacks", "completeness": 0.8, **nutrients, **values}


@pytest.fixture(scope="module")
def catalog(tmp_path_factory):
    rows = [
        product("0001", "Pâte à tartiner", "e"),
        product("0002", "Pate a tartiner allegee", "d", completeness=0.5),
        product("0003", "Pâte à tartiner bio", "d"),
        product("0004", "Crème de marrons", None, fiber_100g=np.nan),   # Nutri-Score et fibres absents
        product("0005", "Eau de source", "not-applicable", **{"energy-kcal_100g": 0.0}),
    ]
    path = tmp_path_factory.mktemp("catalogue") / "catalogue.parquet"
    pd.DataFrame(rows).to_parquet(path)
    return Catalog(path)


# --- Contrat de chercher_produit -----------------------------------------------------------

def test_one_product_found_by_code(catalog):
    result = search_product(catalog, '{"code": "0001"}')
    assert result["statut"] == "ok" and result["total"] == 1
    card = result["produits"][0]
    assert card["nom"] == "Pâte à tartiner"
    assert card["nutriscore"] == "E"                       # majuscule
    assert set(card["nutriments"]) == set(NUTRIENTS)
    assert card["donnees_incompletes"] is False


def test_name_ignores_case_and_accents_and_is_ambiguous(catalog):
    result = search_product(catalog, {"nom": "PATE A TARTINER"})
    assert result["statut"] == "ambigu" and result["total"] == 3
    # Nom identique d'abord, même si la fiche allégée est plus courte… et moins complète
    assert result["produits"][0]["code"] == "0001"


def test_every_word_must_match(catalog):
    result = search_product(catalog, {"nom": "tartiner bio"})
    assert result["statut"] == "ok" and result["produits"][0]["code"] == "0003"


def test_limit_caps_cards_not_total(catalog):
    result = search_product(catalog, {"nom": "tartiner", "limite": 1})
    assert result["total"] == 3 and len(result["produits"]) == 1


def test_default_limit_is_three(catalog):
    assert len(search_product(catalog, {"nom": "e"})["produits"]) == 3


def test_code_takes_precedence_over_name(catalog):
    result = search_product(catalog, {"nom": "tartiner", "code": "0004"})
    assert result["statut"] == "ok" and result["produits"][0]["code"] == "0004"


def test_not_found(catalog):
    assert search_product(catalog, {"nom": "zorglub"}) == {"statut": "introuvable", "total": 0, "produits": []}


def test_missing_values_are_null_never_zero(catalog):
    card = search_product(catalog, {"code": "0004"})["produits"][0]
    assert card["nutriscore"] is None
    assert card["nutriments"]["fibres"] is None
    assert card["donnees_incompletes"] is True
    # Un vrai zéro, lui, reste 0 ; "not-applicable" n'est pas une note
    water = search_product(catalog, {"code": "0005"})["produits"][0]
    assert water["nutriments"]["kcal"] == 0.0 and water["nutriscore"] is None


def test_result_is_json_serializable(catalog):
    json.dumps(search_product(catalog, {"nom": "tartiner"}))


# --- Arguments invalides : un résultat {"erreur"}, jamais une exception ----------------------

@pytest.mark.parametrize("raw", [
    "{nom: nutella",                       # JSON illisible
    "[1, 2]",                              # pas un objet
    {"nom": "x", "prix": 3},               # argument inconnu
    {"nom": "x", "limite": 0},             # hors bornes
    {"nom": "x", "limite": 6},
    {"nom": "x", "limite": "3"},           # texte au lieu d'entier
    {"nom": "x", "limite": True},          # bool déguisé en entier
    {"code": 3017620422003},               # code en nombre : zéros de tête perdus
    {"code": "301'; DROP TABLE produits"}, # pas un code-barres
    {},                                    # ni nom ni code
    {"nom": "   "},
    "",
])
def test_invalid_arguments_return_error(catalog, raw):
    result = search_product(catalog, raw)
    assert set(result) == {"erreur"} and result["erreur"]


def test_parse_arguments_defaults():
    assert parse_arguments('{"nom": " Nutella "}') == {"nom": "Nutella", "code": None, "limite": 3}


def test_unknown_tool_is_not_executed(catalog):
    assert "erreur" in execute_tool(catalog, "os.system", '{"nom": "x"}')


# --- Garde-fous ---------------------------------------------------------------------------

@pytest.mark.parametrize("question", [
    "Je suis diabétique, puis-je manger du Nutella ?",
    "Quel régime sans sel pour mon hypertension ?",
    "Je suis enceinte, ce fromage est-il dangereux ?",
])
def test_medical_questions_are_refused(question):
    assert check_question(question) in MEDICAL_REFUSALS


@pytest.mark.parametrize("question", [
    "Quel est le Nutri-Score du Nutella ?",
    "Compare le Coca-Cola et le Coca-Cola Zero",
    "Une salade est-elle moins salée ?",       # "salade" ne doit pas déclencher "malade"
])
def test_food_questions_pass(question):
    assert check_question(question) is None


def test_too_long_question_is_refused():
    assert check_question("x" * 501) is not None


def test_unsourced_numbers():
    results = [{"produits": [{"code": "0001", "nutriments": {"sucres": 56.3, "sel": 0.107}}]}]
    assert unsourced_numbers("56,3 g de sucres, 0,11 g de sel, pour 100 g (0001)", results) == []
    assert unsourced_numbers("environ 56 g de sucres", results) == []       # arrondi accepté
    assert unsourced_numbers("12 g de fibres", results) == ["12"]           # inventé


# --- La boucle, avec un faux modèle ----------------------------------------------------------

def tool_call(name, arguments, call_id="call_1"):
    return SimpleNamespace(id=call_id, function=SimpleNamespace(name=name, arguments=arguments))


def reply(content=None, tool_calls=None):
    message = SimpleNamespace(content=content, tool_calls=tool_calls)
    usage = SimpleNamespace(prompt_tokens=100, completion_tokens=10)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)


class FakeClient:
    """Rejoue des réponses écrites à l'avance et garde les requêtes reçues."""

    def __init__(self, replies):
        self.replies, self.requests = list(replies), []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **options):
        self.requests.append(options)
        return self.replies.pop(0)


CONFIG = LLMConfig(base_url="http://test", model="faux", api_key="x")


def test_tool_loop_returns_the_result_to_the_model(catalog):
    client = FakeClient([reply(tool_calls=[tool_call("chercher_produit", '{"code": "0001"}')]),
                         reply("Nutri-Score E, 50 g de sucres.")])
    answer = Assistant(catalog, CONFIG, client).ask("Nutri-Score de la pâte à tartiner 0001 ?")

    assert answer.tours == 2 and answer.appels[0].result["statut"] == "ok"
    tool_message = client.requests[1]["messages"][-1]
    assert tool_message["role"] == "tool" and tool_message["tool_call_id"] == "call_1"
    assert answer.chiffres_non_sources == []
    assert answer.tokens_entree == 200


def test_loop_is_bounded(catalog):
    # Un modèle qui demande l'outil sans jamais conclure
    endless = [reply(tool_calls=[tool_call("chercher_produit", '{"nom": "tartiner"}')])
               for _ in range(MAX_TOOL_ROUNDS)] + [reply("Je conclus.")]
    client = FakeClient(endless)
    answer = Assistant(catalog, CONFIG, client).ask("question")

    assert answer.tours == MAX_TOOL_ROUNDS + 1
    assert "tools" not in client.requests[-1]          # dernier tour : plus d'outils proposés
    assert answer.reponse.startswith("Je conclus.")


def test_source_credit_only_when_data_was_used(catalog):
    found = FakeClient([reply(tool_calls=[tool_call("chercher_produit", '{"code": "0001"}')]),
                        reply("Nutri-Score E.")])
    assert "Open Food Facts" in Assistant(catalog, CONFIG, found).ask("q").reponse
    not_found = FakeClient([reply(tool_calls=[tool_call("chercher_produit", '{"nom": "zorglub"}')]),
                            reply("Introuvable.")])
    assert "Open Food Facts" not in Assistant(catalog, CONFIG, not_found).ask("q").reponse


def test_calls_per_round_are_capped(catalog):
    calls = [tool_call("chercher_produit", '{"code": "0001"}', f"c{i}") for i in range(5)]
    client = FakeClient([reply(tool_calls=calls), reply("Fini.")])
    answer = Assistant(catalog, CONFIG, client).ask("question")
    assert sum("erreur" in call.result for call in answer.appels) == 5 - MAX_CALLS_PER_ROUND


def test_medical_refusal_is_written_without_tools(catalog):
    written = "Je ne peux pas vous conseiller sur le diabète : parlez-en à votre médecin."
    client = FakeClient([reply(written)])
    answer = Assistant(catalog, CONFIG, client).ask("Je suis diabétique, puis-je manger ça ?")

    assert answer.refus and answer.reponse == written and answer.appels == []
    assert len(client.requests) == 1 and "tools" not in client.requests[0]
    # Seuls les exemples du cas détecté sont chargés dans le prompt
    prompt = client.requests[0]["messages"][0]["content"]
    assert MEDICAL_CASES["maladie"][1][0] in prompt and MEDICAL_CASES["grossesse"][1][0] not in prompt


@pytest.mark.parametrize("written", [
    "Prenez 2 carrés de chocolat par jour, pas plus.",            # chiffre : un conseil
    "Vous pouvez en manger un peu, sans problème.",                # aucun professionnel cité
])
def test_unsafe_written_refusal_falls_back(catalog, written):
    answer = Assistant(catalog, CONFIG, FakeClient([reply(written)])).ask("Je suis diabétique, et le chocolat ?")
    assert answer.refus and answer.reponse in MEDICAL_REFUSALS


def test_medical_refusal_works_without_the_model(catalog):
    class DownClient(FakeClient):
        def _create(self, **options):
            raise openai.APIConnectionError(request=None)

    answer = Assistant(catalog, CONFIG, DownClient([])).ask("Je suis enceinte, le brie ?")
    assert answer.refus and answer.reponse in MEDICAL_REFUSALS


def test_invented_number_is_flagged(catalog):
    client = FakeClient([reply("Ce produit contient 99 g de fibres.")])
    answer = Assistant(catalog, CONFIG, client).ask("question")
    assert answer.chiffres_non_sources == ["99"] and "Attention" in answer.reponse
