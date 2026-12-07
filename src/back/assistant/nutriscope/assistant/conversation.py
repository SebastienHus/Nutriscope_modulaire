"""
Conversation multi-tours avec mémoire courte (TP 21), en LangChain / LangGraph.

``Assistant.ask`` répond à **une** question : il ne se souvient de rien. ``Conversation`` garde les
derniers échanges et les redonne au modèle à chaque question, pour que « pourquoi ? » ou « et en
bio ? » aient un sens.

    conversation = Conversation(Assistant.from_env())
    conversation.ask("Le Nutella est-il bon ?")
    conversation.ask("Propose mieux")            # le modèle voit l'échange précédent

Briques LangChain / LangGraph :

- l'état de la conversation est un ``MessagesState`` de LangGraph : une liste de messages LangChain
  (``HumanMessage`` / ``AIMessage``), fusionnée par le réducteur ``add_messages`` ;
- il est sauvegardé par un *checkpointer* (``InMemorySaver``), une conversation par ``thread_id`` :
  c'est la « persistance » que LangChain recommande pour la mémoire à court terme ;
- la mémoire **courte** est faite par ``trim_messages`` : seuls les ``max_exchanges`` derniers
  échanges sont gardés, les plus anciens sont **supprimés** de l'état (``RemoveMessage``).

Le graphe a deux nœuds : ``reformuler`` (facultatif, ``rewrite=True``) réécrit une relance en
question autonome (``rewrite.py`` : « et en bio ? » -> « propose une alternative bio au Nutella
B-Ready (code ...) ») ; ``assistant`` appelle ``Assistant.ask`` avec cette question et l'historique :
la boucle d'outils (refus médical, scanner, revue des chiffres...) n'est pas réécrite. La mémoire
garde la question **originale** ; la question réécrite ne sert qu'au tour en cours.

Pourquoi une mémoire courte : le contexte de llama.cpp est de 4 096 tokens (prompt système + outils
+ résultats) ; une mémoire sans limite finirait par couper les réponses. On garde la question et le
**texte final** de l'assistant, pas les messages d'outil (trop longs) ; seule une note
``[Produits vus : nom (code)]`` y est ajoutée, pour que « propose mieux » retrouve le code-barres. Supprimer les anciens messages
de l'état, et pas seulement ne pas les envoyer, c'est aussi garder le moins de données possible (RGPD).

Ce qui n'est pas dans l'état sauvegardé : la réponse complète (``AssistantAnswer`` : outils, tokens,
latence). Ce n'est pas une donnée de conversation, et LangGraph refusera bientôt de relire un type
Python non déclaré depuis un checkpoint. Elle est rendue par ``ask`` et écrite dans le journal.

Écartés : ``InMemoryChatMessageHistory`` et ``RunnableWithMessageHistory`` (dépréciés dans
langchain-core 1.8, qui renvoie vers la persistance de LangGraph) ; ``create_agent`` de ``langchain``
(il faudrait réécrire toute la boucle d'outils).
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, RemoveMessage, HumanMessage, trim_messages
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph

from .journal import DEFAULT_LOG, log_exchange
from .rewrite import standalone_question

MAX_EXCHANGES = 3


class ConversationState(MessagesState):
    """Les messages, plus la question réécrite du tour en cours (vidée à la fin du tour)."""
    standalone: str


def keep_last_exchanges(messages: list[BaseMessage], max_exchanges: int) -> list[BaseMessage]:
    """Les ``max_exchanges`` derniers échanges (2 messages chacun : question, puis réponse)."""
    return trim_messages(
        messages,
        max_tokens=2 * max_exchanges,   # limite exprimée dans l'unité de token_counter
        token_counter=len,              # on compte des messages, pas des tokens
        strategy="last",                # on garde les plus récents
        start_on="human",               # jamais une réponse sans sa question
    )


MAX_REMEMBERED_PRODUCTS = 3


def remembered_text(answer) -> str:
    """Texte de l'assistant gardé en mémoire : sa réponse, plus une note ``[Produits vus : nom (code)]``.

    Les messages d'outil ne sont pas gardés (trop longs) ; sans cette note, le code-barres rendu par
    chercher_produit serait perdu au tour suivant, et le modèle inventerait un code de mémoire pour
    « propose mieux ». La note ne contient que nom et code : quelques tokens, aucune valeur nutritionnelle.
    """
    seen: dict[str, str] = {}
    for trace in answer.tool_calls:
        if trace.result.get("statut") != "ok":
            continue
        for product in trace.result.get("produits") or []:
            if product.get("code"):
                seen.setdefault(product["code"], product.get("nom") or "sans nom")
    if not seen:
        return answer.text
    note = ", ".join(f"{name} (code {code})" for code, name in list(seen.items())[:MAX_REMEMBERED_PRODUCTS])
    return f"{answer.text}\n[Produits vus : {note}]"


class Conversation:
    def __init__(self, assistant, max_exchanges: int = MAX_EXCHANGES, log_path: Path | None = DEFAULT_LOG,
                 rewrite: bool = False):
        self.assistant = assistant
        self.rewrite = rewrite                        # True : relance réécrite avant l'agent (un appel de plus)
        self.max_exchanges = max_exchanges
        self.log_path = log_path                      # None : pas de journal (tests)
        self.checkpointer = InMemorySaver()           # en mémoire : perdue à l'arrêt du processus
        self.thread_id = str(uuid.uuid4())            # une conversation = un fil
        self._last_answer = None                      # réponse complète du dernier tour (hors état)
        self._rewrite_reply = None                    # appel de reformulation du tour, pour les mesures

        builder = StateGraph(ConversationState)
        builder.add_node("reformuler", self._rewrite)
        builder.add_node("assistant", self._answer)
        builder.add_edge(START, "reformuler")
        builder.add_edge("reformuler", "assistant")
        builder.add_edge("assistant", END)
        self.graph = builder.compile(checkpointer=self.checkpointer)

    @property
    def config(self) -> RunnableConfig:
        return {"configurable": {"thread_id": self.thread_id}}

    def _rewrite(self, state: ConversationState) -> dict[str, Any]:
        """Nœud du graphe : la relance devient une question autonome (ou reste telle quelle)."""
        *history, question = state["messages"]
        self._rewrite_reply = None
        if not self.rewrite:
            return {"standalone": question.content}
        result = standalone_question(self.assistant.model, self.assistant.config, question.content, history)
        self._rewrite_reply = result.reply
        return {"standalone": result.question}

    def _answer(self, state: ConversationState, config: RunnableConfig) -> dict[str, Any]:
        """Nœud du graphe : la question (réécrite), avec l'historique déjà borné, passe à l'assistant."""
        *history, question = state["messages"]
        standalone = state.get("standalone") or question.content
        image = config["configurable"].get("image")
        answer = self.assistant.ask(standalone, image=image, history=history)
        answer.question = question.content
        if standalone != question.content:
            answer.standalone_question = standalone
        self._add_rewrite_measures(answer)
        self._last_answer = answer

        if answer.outcome.startswith("error"):
            # Service indisponible : sa réponse générique n'apprend rien au modèle, on oublie la question
            return {"messages": [RemoveMessage(id=question.id)], "standalone": ""}

        reply = AIMessage(remembered_text(answer))
        kept = {message.id for message in keep_last_exchanges([*history, question, reply], self.max_exchanges)}
        forgotten = [RemoveMessage(id=message.id) for message in [*history, question] if message.id not in kept]
        return {"messages": [*forgotten, reply], "standalone": ""}

    def _add_rewrite_measures(self, answer) -> None:
        """L'appel de reformulation compte dans les mesures du tour (appels, tokens, coût, latence)."""
        reply = self._rewrite_reply
        if reply is None:
            return
        answer.model_calls += 1
        answer.input_tokens += reply.input_tokens
        answer.output_tokens += reply.output_tokens
        answer.cost += reply.cost
        answer.latency_s += reply.latency_s

    def history(self) -> list[BaseMessage]:
        """Messages gardés en mémoire, du plus ancien au plus récent (déjà bornés)."""
        return self.graph.get_state(self.config).values.get("messages", [])

    def ask(self, question: str, image: Any = None):
        """Pose la question avec l'historique. Un échange en erreur (service indisponible) n'est pas
        retenu, mais il est quand même journalisé."""
        config = {"configurable": {**self.config["configurable"], "image": image}}
        self.graph.invoke({"messages": [HumanMessage(question)]}, config=config)
        answer = self._last_answer
        if self.log_path is not None:
            log_exchange(answer, self.log_path)
        return answer

    def reset(self) -> None:
        """Oublie la conversation : le fil est effacé du checkpointer."""
        self.checkpointer.delete_thread(self.thread_id)
