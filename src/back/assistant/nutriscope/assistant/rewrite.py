"""
Reformulation d'une relance en question autonome (TP 21), avant l'agent.

« Et en bio ? » ne dit pas de quel produit on parle : le modèle 4B, qui voit l'historique, recopie
alors la réponse précédente en l'appelant « bio ». Un premier appel au modèle, **sans outil**, réécrit
la relance avec le produit et son code-barres (pris dans la note ``[Produits vus]`` de l'historique) :

    « Et en bio ? »  ->  « Propose une alternative bio mieux notée au Nutella B-Ready (code 8000500264850). »

L'agent reçoit cette question, avec l'historique. La mémoire garde la question **originale**.

Garde-fous écrits en code : la question originale est utilisée telle quelle au premier tour (pas
d'historique), pour une question médicale (la réécriture ne doit pas pouvoir effacer « je suis
diabétique »), si le modèle échoue, rend une réponse vide ou trop longue, ou invente un code-barres.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .behavior import load_behavior
from .client import ModelReply, describe_error
from .guards import medical_refusal
from .lc_model import chat_lc

log = logging.getLogger(__name__)

REWRITE_PROMPT_PATH = Path(__file__).resolve().parent / "rewrite_prompt.txt"
MAX_REWRITE_LENGTH = 300            # au-delà, le modèle a répondu au lieu de réécrire
_BARCODE = re.compile(r"(?<!\d)\d{8,13}(?!\d)")
_ROLES = {"human": "Utilisateur", "user": "Utilisateur", "ai": "Assistant", "assistant": "Assistant"}


@dataclass
class Rewrite:
    question: str                   # question à donner à l'agent (l'originale si rien n'a été réécrit)
    reply: ModelReply | None = None # appel au modèle, pour les mesures (None : pas d'appel)


def _role_and_text(message: Any) -> tuple[str, str]:
    if isinstance(message, dict):
        return message.get("role", ""), message.get("content") or ""
    return getattr(message, "type", ""), getattr(message, "content", "") or ""


def transcript(history: list, question: str) -> str:
    """L'historique en un seul texte : le modèle le lit comme une donnée, il ne poursuit pas la conversation."""
    lines = ["Historique :"]
    for message in history:
        role, text = _role_and_text(message)
        lines.append(f"{_ROLES.get(role, role)} : {text}")
    lines += [f"Dernière question : {question}", "Question réécrite :"]
    return "\n".join(lines)


def clean(text: str) -> str:
    """Première ligne non vide, sans préfixe « Question réécrite : » ni guillemets."""
    line = next((line.strip() for line in (text or "").splitlines() if line.strip()), "")
    line = re.sub(r"^question réécrite\s*:\s*", "", line, flags=re.IGNORECASE)
    return line.strip(" \"'«»“”")


def invented_codes(rewritten: str, history: list, question: str) -> list[str]:
    """Codes-barres de la réécriture qui ne figurent ni dans l'historique ni dans la question."""
    known = " ".join([question, *(_role_and_text(message)[1] for message in history)])
    return [code for code in _BARCODE.findall(rewritten) if code not in known]


def standalone_question(model, config, question: str, history: list, prompt_path: Path = REWRITE_PROMPT_PATH) -> Rewrite:
    """Question autonome pour l'agent. Ne lève jamais d'exception : en cas de doute, la question originale."""
    if not history or medical_refusal(question):
        return Rewrite(question)
    messages = [{"role": "system", "content": load_behavior(prompt_path).prompt},
                {"role": "user", "content": transcript(history, question)}]
    try:
        reply = chat_lc(model, config, messages)
    except Exception as exc:  # serveur arrêté... : l'agent essaiera lui-même et rendra l'erreur
        log.warning("rewrite failed: %s", describe_error(exc))
        return Rewrite(question)
    rewritten = clean(reply.content)
    if not rewritten or len(rewritten) > MAX_REWRITE_LENGTH or invented_codes(rewritten, history, question):
        log.info("rewrite rejected: %r", rewritten[:80])
        return Rewrite(question, reply)
    return Rewrite(rewritten, reply)
