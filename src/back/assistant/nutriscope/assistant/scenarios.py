"""
Scénarios multi-tours rejouables (TP 21), sur le **vrai** modèle et le vrai index.

    python -m nutriscope.assistant.scenarios                       # tous les scénarios
    python -m nutriscope.assistant.scenarios --nom bon_pourquoi_mieux_bio
    python -m nutriscope.assistant.scenarios --no-rewrite   # relances données telles quelles

Les scénarios sont dans ``scenarios.json`` (à côté de ce fichier). Chaque tour donne la question et
l'outil qu'on attend de voir appelé (``null`` : aucun outil attendu, la réponse vient de l'historique).
Le script affiche chaque échange (``answer.show()``) puis OK / KO par tour, et rend 1 si un tour est KO.

Format d'un scénario dans ``scenarios.json`` :

    {
      "nom": "bon_pourquoi_mieux_bio",          # identifiant, utilisé par --nom
      "description": "...",                      # facultatif, affichée en en-tête
      "tours": [
        {"question": "Le Nutella est-il bon ?", "outil_attendu": "chercher_produit"},
        {"question": "Pourquoi ?", "outil_attendu": null}
      ]
    }

Tous les scénarios partagent la même ``Conversation`` : elle est remise à zéro (``reset``) au début
de chacun, donc un scénario ne voit jamais l'historique du précédent.

Un modèle n'est pas déterministe à 100 % même à température 0 : un KO se relit à la main avant
d'être corrigé (prompt, description d'outil, mémoire).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

SCENARIOS_PATH = Path(__file__).resolve().parent / "scenarios.json"


def load_scenarios(path: Path = SCENARIOS_PATH, name: str | None = None) -> list[dict]:
    """Lit les scénarios du fichier JSON ; tous, ou seulement celui nommé ``name``.

    Un fichier vide (``null``) donne une liste vide. Un ``name`` inconnu lève ``ValueError`` avec la
    liste des noms valides, pour corriger la faute de frappe sans ouvrir le JSON.
    """
    with open(path, "r", encoding="utf-8") as file:
        scenarios = json.load(file) or []

    if name is None:
        return scenarios

    available_names = []
    for scenario in scenarios:
        if scenario["nom"] == name:
            return [scenario]
        available_names.append(scenario["nom"])
    
    raise ValueError(f"Scenario `{name}` non trouvé. Noms valides : {', '.join(available_names)}")


def turn_ok(expected_tool: str | None, called_tools: list[str]) -> bool:
    """Le tour est-il conforme ? ``None`` attendu : aucun outil ne doit être appelé ; sinon l'outil
    attendu doit figurer parmi les appels (d'autres appels en plus sont tolérés)."""
    if expected_tool is None:
        return not called_tools
    return expected_tool in called_tools


def run_scenario(conversation, scenario: dict) -> int:
    """Joue les tours d'un scénario dans une conversation repartie de zéro ; rend le nombre de tours KO.

    Chaque réponse est affichée, suivie de son verdict OK / KO. Un tour KO n'arrête pas le scénario :
    les tours suivants sont joués quand même (avec l'historique tel qu'il est).
    """
    conversation.reset()
    ko_count = 0
    for n, turn in enumerate(scenario["tours"], start=1):
        answer = conversation.ask(turn["question"])
        answer.show()
        is_ok = turn_ok(turn["outil_attendu"], [t.name for t in answer.tool_calls])
        print(f"\n=== {n}. {'OK' if is_ok else 'KO'}")
        ko_count += not is_ok
    return ko_count


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée CLI : joue les scénarios sur le vrai assistant et rend 0 si tout est OK, 1 sinon.

    Les imports sont faits ici et non en tête de module : charger le modèle et l'index est coûteux,
    et ``load_scenarios`` / ``turn_ok`` / ``run_scenario`` restent ainsi testables sans eux.
    """
    from . import Assistant
    from .conversation import Conversation

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", help="ne jouer que ce scénario")
    parser.add_argument("--no-rewrite", action="store_true",
                        help="donner les relances telles quelles à l'agent (sans le nœud reformuler)")
    args = parser.parse_args(argv)

    conversation = Conversation(Assistant.from_env(), rewrite=not args.no_rewrite)
    failures = 0
    for scenario in load_scenarios(name=args.name):
        print(f"\n=== {scenario['nom']} : {scenario.get('description', '')}")
        failures += run_scenario(conversation, scenario)
    print(f"\n{failures} tour(s) KO")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
