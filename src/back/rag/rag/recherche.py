"""
Étape 5 du RAG : `rechercher()`, la recherche sémantique dans les fiches indexées.

Le contrat (imposé par le kit TP 19, il servira tel quel à l'outil repondre_source du TP 21) :

    rechercher(question, k=5, filtres=None) -> list[dict]

- Rend au plus k résultats (1 <= k <= 20), triés par score décroissant : le plus proche d'abord.
- Chaque résultat : {"id": "fiche:<code>", "score": float, "texte": str, "metadonnees": dict}.
- "id" a le format de la colonne sources_attendues de eval/questions.csv.
- "score" = 1 − distance cosinus. 1 : même direction. Plus haut = plus proche.
- "metadonnees" : une clé absente = valeur inconnue. Jamais 0, jamais chaîne vide.
- "filtres" : un filtre `where` de Chroma, par exemple {"rayon": "Boissons"}. None = aucun filtre.
- Question vide ou k hors limites : ValueError. Index vide : liste vide.
- Aucune génération ici : on rend des extraits, pas une réponse.

Usage : python -m rag.recherche "Une pâte à tartiner moins sucrée" [-k 5] [--rayon Boissons]
"""

import argparse

from .embeddings import Vectoriseur, embed_documents, formater_question
from .indexer import collection_fiches

K_MAX = 20

_collection = None  # ouverte au premier appel, puis réutilisée


def collection_par_defaut():
    global _collection
    if _collection is None:
        _collection = collection_fiches()
    return _collection


def rechercher(question: str, k: int = 5, filtres: dict | None = None, *,
               collection=None, vectoriser: Vectoriseur | None = None,
               consigne: bool = True) -> list[dict]:
    """
    Voir le contrat en tête de module.

    Les arguments après l'étoile (*) sont « nommés seulement » : ils servent aux tests
    (une collection temporaire, un faux modèle) et aux mesures (avec ou sans consigne).
    """
    # --- Vérifications d'entrée (fournies par le kit) ---
    if not question or not question.strip():
        raise ValueError("question vide")
    if not 1 <= k <= K_MAX:
        raise ValueError(f"k doit être compris entre 1 et {K_MAX}")

    if collection is None:
        collection = collection_par_defaut()
    if collection.count() == 0:
        return []
    if vectoriser is None:
        vectoriser = embed_documents

    # --- TODO 3 : le vecteur de la question ---
    # Le même modèle que pour les fiches. La consigne « Instruct: » est ajoutée devant
    # la question seulement (jamais devant les fiches).
    texte_question = formater_question(question, consigne)
    vecteur_question = vectoriser([texte_question])[0]

    # --- TODO 4 : interroger la collection ---
    # Chroma accepte plusieurs questions à la fois : on lui donne une liste d'un seul vecteur,
    # et il rend, pour chaque champ, une liste de listes (une liste par question posée).
    reponse = collection.query(
        query_embeddings=[vecteur_question],
        n_results=k,
        where=filtres,
        include=["documents", "metadatas", "distances"],
    )
    ids = reponse["ids"][0]                # [0] : les résultats de notre unique question
    textes = reponse["documents"][0]
    metadonnees = reponse["metadatas"][0]
    distances = reponse["distances"][0]

    # --- TODO 5 : la liste du contrat ---
    # Chroma trie déjà par distance croissante, donc par score décroissant.
    resultats = []
    for identifiant, texte, meta, distance in zip(ids, textes, metadonnees, distances):
        resultats.append({
            "id": identifiant,
            "score": round(1 - distance, 4),
            "texte": texte,
            "metadonnees": dict(meta) if meta else {},  # Chroma rend None si la fiche n'a aucune métadonnée
        })
    return resultats


def main() -> None:
    parser = argparse.ArgumentParser(description="Cherche les fiches les plus proches d'une question.")
    parser.add_argument("question")
    parser.add_argument("-k", type=int, default=5)
    parser.add_argument("--rayon", default=None, help="filtre sur la métadonnée rayon")
    parser.add_argument("--sans-consigne", action="store_true", help="vectorise la question sans consigne")
    args = parser.parse_args()

    filtres = {"rayon": args.rayon} if args.rayon else None
    resultats = rechercher(args.question, k=args.k, filtres=filtres, consigne=not args.sans_consigne)

    for rang, resultat in enumerate(resultats, start=1):
        meta = resultat["metadonnees"]
        marque = meta.get("marque") or "marque non renseignée"
        print(f"{rang}. {resultat['score']:.3f}  {resultat['id']:<22}  {meta.get('nom', '?')} — {marque}")
    if not resultats:
        print("Aucun résultat : l'index est vide, ou le filtre ne retient aucune fiche.")


if __name__ == "__main__":
    main()
