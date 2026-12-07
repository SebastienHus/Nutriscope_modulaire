"""
Le modèle de l'assistant vu à travers LangChain (TP 21).

Ce module remplace, **pour l'assistant seulement**, l'appel direct au client ``openai`` de
``client.py``. Le scanner d'étiquettes garde ``client.chat`` (images, ``response_format``).

Ce qui ne change pas :

- la boucle de ``agent.py`` (les 7 étapes restent écrites dans notre code) ;
- les messages restent des dictionnaires au format OpenAI ; LangChain les convertit lui-même ;
- la sortie reste un ``ModelReply`` : ``agent.py`` lit les mêmes champs qu'avant.

Ce que LangChain apporte : un objet modèle standard (``BaseChatModel``). Changer de fournisseur
(``ChatOllama``, ``ChatMistralAI``...) ne change plus que ``make_chat_model``.

    model = make_chat_model(config, temperature=0, max_tokens=600)
    reply = chat_lc(model, config, messages, tools=registry.schemas())
"""

from __future__ import annotations

import json
import time
from typing import Any

from .client import THINK_BLOCK, ModelReply
from .config import LLMConfig


def make_chat_model(config: LLMConfig, temperature: float = 0.0, max_tokens: int = 600):
    """
    Crée le modèle LangChain OpenAI à partir de la configuration donnée.
    """
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(
        model=config.chat_model,
        base_url=config.base_url,
        api_key=config.api_key,
        temperature=temperature,
        max_tokens=max_tokens,
        max_retries=1,
        timeout=config.timeout,
        reasoning_effort=config.reasoning_effort
    )


def to_model_reply(ai_message, config: LLMConfig, latency_s: float) -> ModelReply:
    """
    Convertit la réponse de LangChain (un ``AIMessage``) en notre ``ModelReply``.
    """
    # ``.text`` plutôt que ``.content`` : certains fournisseurs rendent une liste de blocs, pas un texte
    content = THINK_BLOCK.sub("", ai_message.text).strip()
    calls = [{"id": call["id"], "name": call["name"], "arguments": json.dumps(call["args"], ensure_ascii=False)}
             for call in (ai_message.tool_calls or [])]
    # Appels illisibles : le texte brut part au registre, qui renverra {"erreur": ...} au modèle.
    # id / nom peuvent manquer : un id de secours garde le lien avec le message d'outil, un nom vide
    # est refusé par le registre comme outil inconnu.
    unreadable = set()
    for index, invalid_call in enumerate(ai_message.invalid_tool_calls or []):
        call_id = invalid_call.get("id") or f"invalid_{index}"
        unreadable.add(call_id)
        calls.append({"id": call_id, "name": invalid_call.get("name") or "",
                      "arguments": invalid_call.get("args") or "", "erreur": invalid_call.get("error")})
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if calls:
        # Dans l'historique, un appel illisible garde ses arguments à "{}" : au tour suivant, LangChain
        # relit ce dict avec json.loads, et un JSON cassé ferait échouer tout l'appel au modèle.
        message["tool_calls"] = [{"id": c["id"], "type": "function",
                                  "function": {"name": c["name"],
                                               "arguments": "{}" if c["id"] in unreadable else c["arguments"]}}
                                 for c in calls]

    args = {}
    if ai_message.usage_metadata is not None:
        args["input_tokens"] = ai_message.usage_metadata["input_tokens"]
        args["output_tokens"] = ai_message.usage_metadata["output_tokens"]
        args["cost"] = config.cost(args["input_tokens"], args["output_tokens"])
    args["finish_reason"] = ai_message.response_metadata.get("finish_reason", "")

    return ModelReply(
        content, calls, message, config.chat_model, latency_s=latency_s, **args
    )


def chat_lc(model, config: LLMConfig, messages: list[dict[str, Any]],
            tools: list[dict[str, Any]] | None = None) -> ModelReply:
    """
    Un appel mesuré au modèle LangChain. Les exceptions (serveur arrêté...) sont laissées à l'appelant,
    comme dans ``client.chat``.
    """
    if tools:
        model = model.bind_tools(tools)
    
    start = time.perf_counter()
    ai_message = model.invoke(messages)
    elapsed = time.perf_counter() - start

    return to_model_reply(ai_message, config, elapsed)
