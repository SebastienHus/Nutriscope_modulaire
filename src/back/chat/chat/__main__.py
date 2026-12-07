"""
Point d'entrée : `python -m nutriscope.assistant [question]`.

Sans argument, lance le serveur web ; avec une question, y répond dans le terminal et
affiche la trace (appels d'outil, résultats, latence, tokens) pour voir la boucle tourner.
"""

import json
import sys

import uvicorn

from .agent import Assistant
from .catalog import Catalog


def main() -> None:
    if len(sys.argv) == 1:
        # Une seule adresse locale : l'assistant n'est pas exposé au reste du réseau
        uvicorn.run("nutriscope.assistant.api:app", host="127.0.0.1", port=8000)
        return

    catalog = Catalog()
    assistant = Assistant(catalog)
    print(f"Modèle : {assistant.config.model} — catalogue : {catalog.path.name} ({len(catalog):,} produits)\n")
    answer = assistant.ask(" ".join(sys.argv[1:]))
    for call in answer.appels:
        print(f"→ {call.name}({call.arguments})")
        print(f"← {json.dumps(call.result, ensure_ascii=False)}\n")
    print(answer.reponse)
    print(f"\n[{answer.tours} appel(s) au modèle, {answer.latence_s:.1f} s, "
          f"{answer.tokens_entree} tokens envoyés / {answer.tokens_sortie} générés]")


if __name__ == "__main__":
    main()
