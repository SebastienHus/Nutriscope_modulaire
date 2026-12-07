"""Route de l'assistant conversationnel.

L'API est sans état : le client envoie la question **et** l'historique de la conversation.
La réponse prend plusieurs secondes (modèle de langage local) : c'est la route lente de l'API,
à surveiller (``llm_request_duration_seconds`` dans Grafana, ``GET /health/latency``).

Exemple ::

    curl -X POST http://127.0.0.1:8000/api/v1/assistant -H "Content-Type: application/json" \\
         -d '{"question": "Le Nutella est-il bien noté ?", "historique": []}'
"""

from __future__ import annotations

from fastapi import APIRouter

from nutriscope_api.api.deps import AssistantDep
from nutriscope_api.schemas.assistant import AssistantRequestDTO, AssistantResponseDTO
from nutriscope_api.schemas.common import error_responses
from nutriscope_api.services import assistant as assistant_service

router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.post("", response_model=AssistantResponseDTO, summary="Poser une question à l'assistant",
             responses=error_responses(422, 503))
def ask(request: AssistantRequestDTO, assistant: AssistantDep) -> AssistantResponseDTO:
    """L'assistant répond à partir du catalogue et des documents de référence (outils : recherche de produit,
    substituts, documents). Il refuse les questions médicales et les sujets hors alimentation.

    ``issue`` dit comment la réponse a été obtenue : ``answered``, ``clarification`` (plusieurs produits
    possibles, l'assistant demande de préciser), ``refused_medical``, ``reviewed`` ou ``fallback``.
    503 : modèle de langage ou index injoignable. Compter plusieurs secondes par réponse.
    """
    history = [message.model_dump() for message in request.historique]
    return AssistantResponseDTO(**assistant_service.ask(assistant, request.question, history))
