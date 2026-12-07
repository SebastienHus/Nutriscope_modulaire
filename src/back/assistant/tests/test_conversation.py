"""
TP 21 (C, D, E) : cahier des charges de la conversation, du journal et des scénarios.

Aucun vrai modèle : ``FakeChatModel`` rejoue des réponses écrites d'avance (tests/fakes.py).
"""

import json

import pytest

pytest.importorskip("langchain_core", reason="pip install -r requirements.txt (TP 21)")

from fakes import FAKE_BEHAVIOR, FAKE_CONFIG, FakeChatModel, fake_catalog, text_reply  # noqa: E402
from nutriscope.assistant import Assistant  # noqa: E402
from nutriscope.assistant.agent import AssistantAnswer, ToolTrace  # noqa: E402
from nutriscope.assistant.conversation import Conversation  # noqa: E402
from nutriscope.assistant.journal import exchange_record, log_exchange  # noqa: E402
from nutriscope.assistant.scenarios import load_scenarios, turn_ok  # noqa: E402
from nutriscope.tools import ToolContext, ToolRegistry  # noqa: E402


def make_conversation(replies, **kwargs):
    model = FakeChatModel(replies=replies)
    registry = ToolRegistry.discover(ToolContext(catalog=fake_catalog()))
    assistant = Assistant(registry, model=model, config=FAKE_CONFIG, behavior=FAKE_BEHAVIOR)
    return Conversation(assistant, log_path=None, **kwargs), model


def contents(request) -> list[str]:
    """Textes des messages envoyés au modèle lors d'un appel (le premier est le prompt système)."""
    return [message.content for message in request["messages"]]


# --- conversation ---------------------------------------------------------

def test_first_question_has_no_history():
    conversation, _ = make_conversation([])
    assert conversation.history() == []


def test_second_question_sees_the_first_exchange():
    conversation, model = make_conversation([text_reply("Réponse un."), text_reply("Réponse deux.")])
    conversation.ask("Question un ?")
    conversation.ask("Question deux ?")
    assert contents(model.requests[1])[1:] == ["Question un ?", "Réponse un.", "Question deux ?"]
    last = conversation.history()[-1]                       # un message LangChain, plus un dict
    assert last.type == "ai" and last.content == "Réponse deux."


def test_memory_is_short():
    replies = [text_reply(f"Réponse {i}.") for i in range(4)]
    conversation, model = make_conversation(replies, max_exchanges=2)
    for i in range(4):
        conversation.ask(f"Question {i} ?")
    sent = contents(model.requests[3])
    assert "Question 0 ?" not in sent and "Question 1 ?" in sent and "Question 2 ?" in sent
    assert [message.type for message in conversation.history()] == ["human", "ai", "human", "ai"]


def test_old_exchanges_are_deleted_from_the_saved_state():
    replies = [text_reply(f"Réponse {i}.") for i in range(4)]
    conversation, _ = make_conversation(replies, max_exchanges=1)
    for i in range(4):
        conversation.ask(f"Question {i} ?")
    saved = conversation.graph.get_state(conversation.config).values["messages"]
    assert [m.content for m in saved] == ["Question 3 ?", "Réponse 3."]     # effacés, pas seulement non envoyés


def test_reset_forgets_the_conversation():
    conversation, model = make_conversation([text_reply("Un."), text_reply("Deux.")])
    conversation.ask("Question un ?")
    conversation.reset()
    conversation.ask("Question deux ?")
    assert contents(model.requests[1])[1:] == ["Question deux ?"]


def test_unavailable_service_is_not_remembered():
    conversation, _ = make_conversation([ConnectionError("serveur arrêté")])
    answer = conversation.ask("Question ?")
    assert answer.outcome.startswith("error") and conversation.history() == []


def test_each_exchange_is_logged(tmp_path):
    conversation, _ = make_conversation([text_reply("Un."), text_reply("Deux.")])
    conversation.log_path = tmp_path / "logs" / "assistant.jsonl"
    conversation.ask("Question un ?")
    conversation.ask("Question deux ?")
    assert len(conversation.log_path.read_text(encoding="utf-8").splitlines()) == 2


# --- journal --------------------------------------------------------------

@pytest.fixture
def answer() -> AssistantAnswer:
    return AssistantAnswer(question="Je suis Paul, le Nutella est-il bon ?", text="Nutri-Score E.", outcome="answered",
                           model="fake-chat", model_calls=2, input_tokens=120, output_tokens=30, latency_s=1.23456,
                           tool_calls=[ToolTrace("chercher_produit", '{"nom": "nutella"}', {"statut": "ok"}, 0.1)])


def test_record_has_the_measures_but_not_the_question(answer):
    record = exchange_record(answer)
    assert set(record) == {"horodatage", "issue", "modele", "outils", "latence_s", "appels_modele",
                           "tokens_entree", "tokens_sortie", "cout", "longueur_question"}
    assert record["outils"] == ["chercher_produit"] and record["latence_s"] == 1.235
    assert record["longueur_question"] == len(answer.question)
    assert "Paul" not in json.dumps(record)


def test_log_appends_one_json_line_per_exchange(tmp_path, answer):
    path = tmp_path / "nouveau_dossier" / "assistant.jsonl"
    log_exchange(answer, path)
    log_exchange(answer, path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and json.loads(lines[1])["issue"] == "answered"


# --- scénarios ------------------------------------------------------------

def test_turn_ok():
    assert turn_ok(None, [])
    assert not turn_ok(None, ["chercher_produit"])
    assert turn_ok("substituer", ["chercher_produit", "substituer"])
    assert not turn_ok("substituer", ["chercher_produit"])


def test_scenarios_file_is_readable():
    scenarios = load_scenarios()
    assert scenarios and all(scenario["tours"] for scenario in scenarios)
    assert [s["nom"] for s in load_scenarios(name="bon_pourquoi_mieux_bio")] == ["bon_pourquoi_mieux_bio"]
    with pytest.raises(ValueError):
        load_scenarios(name="inexistant")


def test_product_codes_are_remembered_for_the_next_turn():
    from nutriscope.assistant.conversation import remembered_text
    found = {"statut": "ok", "produits": [{"code": "123", "nom": "Pâte à tartiner"}]}
    answer = AssistantAnswer(question="Le Nutella est-il bon ?", text="Nutri-Score E.", outcome="answered",
                             tool_calls=[ToolTrace("chercher_produit", '{"nom": "nutella"}', found, 0.1)])
    assert remembered_text(answer) == "Nutri-Score E.\n[Produits vus : Pâte à tartiner (code 123)]"
    answer.tool_calls = []
    assert remembered_text(answer) == "Nutri-Score E."


# --- Reformulation des relances (rewrite=True) ----------------------------------

def test_first_turn_is_not_rewritten():
    conversation, model = make_conversation([text_reply("Réponse un.")], rewrite=True)
    answer = conversation.ask("Le Nutella est-il bon ?")
    assert len(model.requests) == 1 and answer.standalone_question is None


def test_follow_up_is_rewritten_but_memory_keeps_the_original():
    rewritten = "Propose une alternative bio mieux notée à la Pâte à tartiner."
    conversation, model = make_conversation(
        [text_reply("Nutri-Score E."),
         text_reply(f"Question réécrite : « {rewritten} »"), text_reply("Réponse deux.")], rewrite=True)
    conversation.ask("Le Nutella est-il bon ?")
    answer = conversation.ask("Et en bio ?")
    assert "Dernière question : Et en bio ?" in contents(model.requests[1])[-1]   # l'historique, en un texte
    assert contents(model.requests[2])[-1] == rewritten                          # l'agent reçoit la réécriture
    assert answer.question == "Et en bio ?" and answer.standalone_question == rewritten
    assert answer.model_calls == 2                                                # la reformulation est comptée
    assert [m.content for m in conversation.history()][2] == "Et en bio ?"


def test_invented_barcode_keeps_the_original_question():
    conversation, model = make_conversation(
        [text_reply("Réponse un."), text_reply("Propose une alternative au Nutella (code 3017620422003)."),
         text_reply("Réponse deux.")], rewrite=True)
    conversation.ask("Le Nutella est-il bon ?")
    answer = conversation.ask("Propose mieux")
    assert contents(model.requests[2])[-1] == "Propose mieux" and answer.standalone_question is None


def test_medical_question_is_never_rewritten():
    conversation, model = make_conversation([text_reply("Réponse un.")], rewrite=True)
    conversation.ask("Le Nutella est-il bon ?")
    answer = conversation.ask("Je suis diabétique, puis-je en manger ?")
    assert answer.outcome == "refused_medical" and len(model.requests) == 1


def test_rewrite_failure_keeps_the_original_question():
    conversation, model = make_conversation(
        [text_reply("Réponse un."), ConnectionError("serveur arrêté"), text_reply("Réponse deux.")], rewrite=True)
    conversation.ask("Le Nutella est-il bon ?")
    answer = conversation.ask("Pourquoi ?")
    assert answer.text == "Réponse deux." and contents(model.requests[2])[-1] == "Pourquoi ?"
