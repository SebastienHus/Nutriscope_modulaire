"""
Journal de l'assistant (TP 21, utilisé en phase 7) : une ligne JSON par échange.

    log_exchange(answer)        # ajoute une ligne à data/logs/assistant.jsonl

Même format que ``data/logs/pipeline_runs.jsonl`` (JSON Lines : un objet JSON par ligne, facile à
relire avec pandas ``read_json(..., lines=True)`` ou à envoyer à Loki plus tard).

Ce qu'on écrit, et ce qu'on n'écrit pas (minimisation des données, RGPD, C4.5) : les mesures
(outils, latence, tokens, coût, issue) mais **pas le texte de la question**, où un utilisateur peut
écrire des informations personnelles ou de santé. Seule sa longueur est gardée.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..options import DATA_PATH

DEFAULT_LOG = DATA_PATH / "logs" / "assistant.jsonl"


def exchange_record(answer) -> dict[str, Any]:
    return {
        "horodatage": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "issue": answer.outcome,
        "modele": answer.model,
        "outils": [call.name for call in answer.tool_calls],
        "latence_s": round(answer.latency_s, 3),
        "appels_modele": answer.model_calls,
        "tokens_entree": answer.input_tokens,
        "tokens_sortie": answer.output_tokens,
        "cout": answer.cost,
        "longueur_question": len(answer.question)
    }


def log_exchange(answer, path: Path = DEFAULT_LOG) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    record = exchange_record(answer)
    with open(path, "a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False))
        file.write("\n")
