"""
Étape 6 du RAG : mesurer la recherche. La bonne fiche est-elle dans le top k ? (kit TP 19)

On pose à `rechercher()` les questions de type `produit` et `comparaison` de
eval/questions.csv, et on compare les fiches trouvées aux fiches attendues :

- attendus : les fiche:<code> de la colonne sources_attendues (séparés par |) ;
- trouves  : les ids rendus par rechercher(question, k) ;
- rang     : position de la première fiche attendue trouvée (vide si aucune) ;
- hit      : 1 si TOUTES les fiches attendues sont dans le top k, sinon 0.

Deux chiffres en sortent :
- hit@k : la part des questions dont toutes les fiches attendues sont dans le top k ;
- MRR (Mean Reciprocal Rank) : la moyenne de 1 / rang. Une fiche trouvée en 1re position
  rapporte 1, en 2e position 0,5, en 5e position 0,2, absente 0. Le MRR récompense une
  bonne fiche trouvée TÔT, ce que le hit@k ne voit pas.

Usage : python -m rag.evaluation [--k 5] [--sans-consigne]
"""

import argparse
import csv
from collections.abc import Callable
from pathlib import Path

from .chemins import CHEMIN_QUESTIONS, CHEMIN_RETRIEVAL

CHEMIN_RESULTATS = CHEMIN_RETRIEVAL
TYPES = ("produit", "comparaison")
COLONNES = ["id", "type", "forme", "attendus", "trouves", "rang", "hit"]


def lire_questions(chemin: str | Path = CHEMIN_QUESTIONS) -> list[dict]:
    with open(chemin, encoding="utf-8", newline="") as fichier:
        return list(csv.DictReader(fichier, delimiter=";"))


def attendus_fiches(sources: str | None) -> list[str]:
    """ "fiche:1|fiche:2|doc:x" donne ["fiche:1", "fiche:2"] : seules les fiches nous intéressent ici."""
    attendus = []
    for source in (sources or "").split("|"):
        source = source.strip()
        if source.startswith("fiche:"):
            attendus.append(source)
    return attendus


def mesurer_une_question(question: dict, rechercher: Callable, k: int) -> dict:
    """Une ligne du fichier de résultats, pour une question."""
    attendus = attendus_fiches(question.get("sources_attendues"))
    trouves = [resultat["id"] for resultat in rechercher(question["question"], k=k)]

    # Les rangs (1 = premier) des fiches attendues qui ont été trouvées
    rangs = []
    for attendu in attendus:
        if attendu in trouves:
            rangs.append(trouves.index(attendu) + 1)
    rangs.sort()

    return {
        "id": question["id"],
        "type": question["type"],
        "forme": question.get("forme", ""),
        "attendus": "|".join(attendus),
        "trouves": "|".join(trouves),
        "rang": rangs[0] if rangs else "",
        "hit": 1 if len(rangs) == len(attendus) else 0,
    }


def mesurer(questions: list[dict], rechercher: Callable, k: int = 5,
            types: tuple[str, ...] = TYPES) -> list[dict]:
    """Une ligne par question retenue (bon type, au moins une fiche attendue)."""
    lignes = []
    for question in questions:
        if question.get("type") not in types:
            continue
        if not attendus_fiches(question.get("sources_attendues")):
            continue
        lignes.append(mesurer_une_question(question, rechercher, k))
    return lignes


def hit_rate(lignes: list[dict]) -> float:
    if not lignes:
        return 0.0
    return sum(ligne["hit"] for ligne in lignes) / len(lignes)


def mrr(lignes: list[dict]) -> float:
    """Moyenne de 1 / rang ; une question sans fiche attendue trouvée compte pour 0."""
    if not lignes:
        return 0.0
    total = 0.0
    for ligne in lignes:
        if ligne["rang"] != "":
            total += 1 / ligne["rang"]
    return total / len(lignes)


def synthese_par(lignes: list[dict], colonne: str) -> dict[str, dict]:
    """hit et MRR regroupés par une colonne ("type" ou "forme")."""
    groupes: dict[str, list[dict]] = {}
    for ligne in lignes:
        groupes.setdefault(ligne[colonne], []).append(ligne)
    return {nom: {"questions": len(groupe), "hits": sum(l["hit"] for l in groupe),
                  "hit_rate": round(hit_rate(groupe), 3), "mrr": round(mrr(groupe), 3)}
            for nom, groupe in groupes.items()}


def ecrire(lignes: list[dict], chemin: str | Path = CHEMIN_RESULTATS) -> None:
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with open(chemin, "w", encoding="utf-8", newline="") as fichier:
        ecrivain = csv.DictWriter(fichier, fieldnames=COLONNES, delimiter=";")
        ecrivain.writeheader()
        ecrivain.writerows(lignes)


def main() -> None:
    from .recherche import rechercher  # importé ici : le module se teste sans Chroma ni Ollama

    parser = argparse.ArgumentParser(description="hit@k et MRR des fiches sur les questions produit et comparaison.")
    parser.add_argument("--questions", default=str(CHEMIN_QUESTIONS))
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--sortie", default=str(CHEMIN_RESULTATS))
    parser.add_argument("--sans-consigne", action="store_true")
    args = parser.parse_args()

    def chercher(question: str, k: int) -> list[dict]:
        return rechercher(question, k=k, consigne=not args.sans_consigne)

    questions = lire_questions(args.questions)
    lignes = mesurer(questions, chercher, k=args.k)
    ecrire(lignes, args.sortie)

    hits = sum(ligne["hit"] for ligne in lignes)
    print(f"hit@{args.k} : {hits} / {len(lignes)}   MRR : {mrr(lignes):.3f}")
    for nom, chiffres in synthese_par(lignes, "type").items():
        print(f"  {nom:<12} {chiffres['hits']} / {chiffres['questions']}")

    textes = {question["id"]: question["question"] for question in questions}
    echecs = [ligne for ligne in lignes if not ligne["hit"]]
    if echecs:
        print("\nÉchecs :")
        for ligne in echecs:
            print(f"  {ligne['id']}  rang {ligne['rang'] or '—'}  [{ligne['forme']}]  {textes[ligne['id']]}")
    print(f"\nRésultats dans {args.sortie}")


if __name__ == "__main__":
    main()
