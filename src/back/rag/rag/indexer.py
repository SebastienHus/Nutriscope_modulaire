"""
Étape 4 du RAG : ranger les fiches et leurs vecteurs dans une base vectorielle (Chroma).

Pourquoi une base, si NumPy suffit (étape 3) ? Quatre raisons, vues en cours :
- persistance : les vecteurs sont calculés une fois, puis relus depuis le disque ;
- filtres : chercher dans un seul rayon, ou parmi les Nutri-Score A et B ;
- mise à jour : remplacer une fiche sans tout reconstruire ;
- échelle : un index approché (HNSW) évite de comparer la question à toutes les fiches.

L'indexation est « rejouable » : la relancer ne crée aucun doublon, et une fiche corrigée
remplace l'ancienne. C'est le rôle de `upsert` (« update or insert ») : si l'identifiant
existe déjà, la fiche est mise à jour ; sinon, elle est ajoutée. `add`, lui, refuse un
identifiant déjà présent.

Usage, à la racine du dépôt :
    python -m rag.indexer                  # toutes les fiches de rag/data/corpus/fiches
    python -m rag.indexer --reconstruire   # repart d'une collection vide
    python -m rag.indexer --limite 500     # repli : fiches citées dans eval/questions.csv
                                                      # + 500 fiches tirées avec une graine fixe
"""

import argparse
import csv
import json
import random
import time
from pathlib import Path

import chromadb

from .chemins import CHEMIN_INDEX, CHEMIN_QUESTIONS, DOSSIER_FICHES
from .embeddings import TAILLE_LOT, Vectoriseur, embed_documents

NOM_COLLECTION = "fiches"
CLES = ("code", "nom", "marque", "rayon", "nutriscore", "source")


def collection_fiches(chemin: str | Path = CHEMIN_INDEX, reconstruire: bool = False):
    """
    La collection Chroma des fiches. Réglage commun à toute la promo (fourni par le kit) :
    - "space": "cosine" : Chroma mesure une distance cosinus (1 − cosinus, entre 0 et 2) ;
    - embedding_function=None : Chroma ne vectorise rien lui-même, on lui donne nos vecteurs.
    """
    client = chromadb.PersistentClient(path=str(chemin))  # les données vivent dans ce dossier
    if reconstruire:
        try:
            client.delete_collection(NOM_COLLECTION)
        except Exception:  # la collection n'existait pas encore : rien à supprimer
            pass
    return client.get_or_create_collection(
        NOM_COLLECTION,
        configuration={"hnsw": {"space": "cosine"}},
        embedding_function=None,
    )


# --------------------------------------------------------------------------------------
# TODO 1 du kit : les métadonnées d'une fiche
# --------------------------------------------------------------------------------------

def metadonnees_de(meta: dict) -> dict:
    """
    Les métadonnées d'une fiche, à partir d'une ligne de metadonnees.jsonl.

    - Exactement les six clés de CLES, ni plus ni moins (les autres clés sont ignorées).
    - Une valeur absente ou vide ("") devient None : inconnue, jamais 0, jamais chaîne vide.
    - Le code reste une chaîne, sans espace autour : un code-barres n'est pas un nombre
      (en nombre, 0012970425035 perdrait ses zéros de tête).
    """
    resultat = {}
    for cle in CLES:
        valeur = meta.get(cle)  # .get rend None si la clé est absente

        if isinstance(valeur, str):
            valeur = valeur.strip()
            if valeur == "":
                valeur = None

        resultat[cle] = valeur

    # Le code-barres : toujours du texte, même si le fichier l'avait écrit comme un nombre
    if resultat["code"] is not None:
        resultat["code"] = str(resultat["code"]).strip()

    return resultat


def lire_fiches(dossier: str | Path = DOSSIER_FICHES) -> list[dict]:
    """
    Une entrée par produit : {"id": "fiche:<code>", "texte": ..., "metadonnees": {...}}.

    Les métadonnées viennent de metadonnees.jsonl, le texte du fichier <code>.txt.
    Un code présent deux fois n'est gardé qu'une fois (la dernière ligne l'emporte).
    """
    dossier = Path(dossier)
    chemin_meta = dossier / "metadonnees.jsonl"
    if not chemin_meta.exists():
        raise FileNotFoundError(f"{chemin_meta} introuvable : générez d'abord les fiches "
                                f"(python -m rag.fiches).")

    fiches_par_id = {}
    for ligne in chemin_meta.read_text(encoding="utf-8").splitlines():
        if not ligne.strip():
            continue  # ligne vide en fin de fichier
        metadonnees = metadonnees_de(json.loads(ligne))
        code = metadonnees["code"]
        identifiant = f"fiche:{code}"
        fiches_par_id[identifiant] = {
            "id": identifiant,
            "texte": (dossier / f"{code}.txt").read_text(encoding="utf-8"),
            "metadonnees": metadonnees,
        }
    return list(fiches_par_id.values())


# --------------------------------------------------------------------------------------
# TODO 2 du kit : l'indexation, par lots
# --------------------------------------------------------------------------------------

def indexer(fiches: list[dict], collection, vectoriser: Vectoriseur = embed_documents,
            taille_lot: int = TAILLE_LOT, bavard: bool = False) -> int:
    """
    Range les fiches dans la collection, par lots de `taille_lot`. Rend collection.count().

    Pour chaque lot, Chroma attend quatre listes ALIGNÉES (le i-ème élément de chaque liste
    décrit la même fiche) : ids, embeddings, documents (les textes) et metadatas.

    On utilise upsert et non add :
    - relancer l'indexation ne crée aucun doublon ;
    - une fiche modifiée remplace l'ancienne ;
    - toutes les clés sont envoyées, None compris : avec upsert, une clé envoyée à None est
      supprimée dans Chroma, alors qu'une clé omise garderait son ancienne valeur.
      (add, lui, refuse les None : « TypeError … MetadataValue ».)
    """
    nombre_de_lots = (len(fiches) + taille_lot - 1) // taille_lot  # division arrondie au-dessus

    for numero_lot, debut in enumerate(range(0, len(fiches), taille_lot), start=1):
        lot = fiches[debut:debut + taille_lot]

        # Les quatre listes alignées
        ids = [fiche["id"] for fiche in lot]
        textes = [fiche["texte"] for fiche in lot]
        metadonnees = [fiche["metadonnees"] for fiche in lot]
        vecteurs = vectoriser(textes)  # le même modèle que pour les questions

        collection.upsert(ids=ids, embeddings=vecteurs, documents=textes, metadatas=metadonnees)

        if bavard:
            print(f"  lot {numero_lot}/{nombre_de_lots} : {len(lot)} fiches indexées")

    return collection.count()


# --------------------------------------------------------------------------------------
# Repli du kit : un index partiel, si l'indexation complète est trop lente
# --------------------------------------------------------------------------------------

def ids_cites(chemin_questions: str | Path = CHEMIN_QUESTIONS) -> set[str]:
    """Les fiches citées dans la colonne sources_attendues, toutes questions confondues."""
    with open(chemin_questions, encoding="utf-8", newline="") as fichier:
        lignes = list(csv.DictReader(fichier, delimiter=";"))
    cites = set()
    for ligne in lignes:
        for source in (ligne.get("sources_attendues") or "").split("|"):
            source = source.strip()
            if source.startswith("fiche:"):
                cites.add(source)
    return cites


def selection_repli(fiches: list[dict], chemin_questions: str | Path, limite: int,
                    graine: int = 42) -> list[dict]:
    """Les fiches citées par le jeu d'évaluation + `limite` fiches tirées au hasard (graine fixe)."""
    cites = ids_cites(chemin_questions)
    gardees = [fiche for fiche in fiches if fiche["id"] in cites]
    autres = [fiche for fiche in fiches if fiche["id"] not in cites]
    random.Random(graine).shuffle(autres)
    return gardees + autres[:limite]


def main() -> None:
    parser = argparse.ArgumentParser(description="Indexe les fiches produits dans Chroma.")
    parser.add_argument("--fiches", default=str(DOSSIER_FICHES))
    parser.add_argument("--index", default=str(CHEMIN_INDEX))
    parser.add_argument("--reconstruire", action="store_true", help="repart d'une collection vide")
    parser.add_argument("--limite", type=int, default=None, help="repli : fiches citées + N fiches tirées")
    parser.add_argument("--questions", default=str(CHEMIN_QUESTIONS))
    args = parser.parse_args()

    fiches = lire_fiches(args.fiches)
    if args.limite is not None:
        fiches = selection_repli(fiches, args.questions, args.limite)
        print(f"Repli : {len(fiches)} fiches. Score flatteur (moins de concurrents) : index complet dès que possible.")

    collection = collection_fiches(args.index, reconstruire=args.reconstruire)
    debut = time.perf_counter()
    total = indexer(fiches, collection, bavard=True)
    duree = time.perf_counter() - debut
    print(f"{len(fiches)} fiches vectorisées et indexées en {duree:.1f} s "
          f"({len(fiches) / duree:.1f} fiches/s). Collection : {total} fiches.")


if __name__ == "__main__":
    main()
