"""
TP 21 : cahier des charges de ``nutriscope.assistant.lc_model``.

Ces tests sont écrits d'avance : ils échouent (NotImplementedError) tant que les TODO ne sont pas
faits. Aucun ne contacte de serveur : le vrai ``ChatOpenAI`` est seulement construit, jamais appelé.
"""

import json

import pytest

pytest.importorskip("langchain_core", reason="pip install -r requirements.txt (TP 21)")

from langchain_core.messages import AIMessage  # noqa: E402

from fakes import FAKE_CONFIG, FakeChatModel, text_reply, tool_reply  # noqa: E402
from nutriscope.assistant.config import LLMConfig  # noqa: E402
from nutriscope.assistant.lc_model import chat_lc, make_chat_model, to_model_reply  # noqa: E402
from nutriscope.tools import ToolError, parse_arguments  # noqa: E402

SCHEMA = {"type": "function", "function": {"name": "chercher_produit", "description": "d",
                                           "parameters": {"type": "object", "properties": {}}}}


# --- étape 2.1 ---------------------------------------------------------------

def test_make_chat_model_reads_the_config():
    model = make_chat_model(FAKE_CONFIG, temperature=0, max_tokens=600)
    assert model.model_name == "fake-chat"
    assert model.openai_api_base == "http://fake/v1"
    assert model.temperature == 0 and model.max_tokens == 600
    assert model.max_retries == 1


# --- étape 2.2 ---------------------------------------------------------------

def test_text_reply_without_think_block():
    message = AIMessage(content="<think>je réfléchis</think> Bonjour",
                        usage_metadata={"input_tokens": 12, "output_tokens": 3, "total_tokens": 15},
                        response_metadata={"finish_reason": "stop"})
    reply = to_model_reply(message, FAKE_CONFIG, latency_s=0.5)
    assert reply.content == "Bonjour"
    assert reply.tool_calls == []
    assert reply.message == {"role": "assistant", "content": "Bonjour"}
    assert (reply.input_tokens, reply.output_tokens) == (12, 3)
    assert reply.finish_reason == "stop" and reply.latency_s == 0.5


def test_tool_call_arguments_become_json_text():
    message = AIMessage(content="", tool_calls=[{"id": "c1", "name": "chercher_produit", "args": {"nom": "pâte"}}])
    reply = to_model_reply(message, FAKE_CONFIG, latency_s=0.0)
    call = reply.tool_calls[0]
    assert (call["id"], call["name"]) == ("c1", "chercher_produit")
    assert isinstance(call["arguments"], str) and json.loads(call["arguments"]) == {"nom": "pâte"}
    # l'historique garde le format OpenAI, comme avec client.chat
    assert reply.message["tool_calls"][0]["function"]["name"] == "chercher_produit"


def test_unreadable_arguments_are_kept_for_the_registry():
    message = AIMessage(content="", invalid_tool_calls=[
        {"type": "invalid_tool_call", "id": "c2", "name": "chercher_produit", "args": "{nom: x", "error": "bad"}])
    reply = to_model_reply(message, FAKE_CONFIG, latency_s=0.0)
    assert [call["id"] for call in reply.tool_calls] == ["c2"]
    with pytest.raises(ToolError):          # le registre renverra {"erreur": ...} au modèle
        parse_arguments(reply.tool_calls[0]["arguments"])
    # l'historique doit rester relisible par LangChain au tour suivant
    assert reply.message["tool_calls"][0]["function"]["arguments"] == "{}"


def test_unreadable_call_without_id_or_name_gets_defaults():
    message = AIMessage(content="", invalid_tool_calls=[
        {"type": "invalid_tool_call", "id": None, "name": None, "args": None, "error": None}])
    call = to_model_reply(message, FAKE_CONFIG, latency_s=0.0).tool_calls[0]
    assert call["id"] and call["name"] == "" and call["arguments"] == ""


def test_content_given_as_blocks_is_read_as_text():
    message = AIMessage(content=[{"type": "text", "text": "<think>x</think>Bon"}, {"type": "text", "text": "jour"}])
    assert to_model_reply(message, FAKE_CONFIG, latency_s=0.0).content == "Bonjour"


def test_missing_usage_counts_zero_tokens_and_cost_uses_prices():
    priced = LLMConfig(provider="api", base_url="http://x/v1", api_key="k", chat_model="m", vision_model="m",
                       price_input=1.0, price_output=2.0)
    assert to_model_reply(AIMessage(content="ok"), priced, 0.0).input_tokens == 0
    message = AIMessage(content="ok", usage_metadata={"input_tokens": 1_000_000, "output_tokens": 1_000_000,
                                                      "total_tokens": 2_000_000})
    assert to_model_reply(message, priced, 0.0).cost == pytest.approx(3.0)


# --- étape 2.3 (a besoin de FakeChatModel, étape 3.1) -------------------------

def test_chat_lc_sends_tools_only_when_given():
    model = FakeChatModel(replies=[tool_reply("chercher_produit", {"nom": "x"}), text_reply("fini")])
    messages = [{"role": "user", "content": "x ?"}]
    first = chat_lc(model, FAKE_CONFIG, messages, tools=[SCHEMA])
    second = chat_lc(model, FAKE_CONFIG, messages)
    assert first.tool_calls[0]["name"] == "chercher_produit" and second.content == "fini"
    assert "tools" in model.requests[0] and "tools" not in model.requests[1]


def test_chat_lc_lets_errors_through():
    model = FakeChatModel(replies=[ConnectionError("serveur arrêté")])
    with pytest.raises(ConnectionError):
        chat_lc(model, FAKE_CONFIG, [{"role": "user", "content": "x"}])
