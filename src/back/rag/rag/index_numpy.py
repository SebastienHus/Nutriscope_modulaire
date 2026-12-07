"""
Étape 3 du RAG : la recherche la plus simple possible, avec NumPy seulement (cours du 17/11).

L'idée tient en trois lignes :
1. on range les vecteurs des fiches dans une matrice M, une ligne par fiche ;
2. on calcule le score de chaque fiche : le cosinus entre son vecteur et celui de la question ;
3. on trie les scores, du plus grand au plus petit, et on garde les k premiers.

Les vecteurs de qwen3-embedding ont une norme de 1. Le cosinus entre deux vecteurs de
norme 1 est alors simplement leur produit scalaire : M @ q donne tous les scores d'un coup.

C'est aussi le repli du kit si Chroma ne s'installe pas : `IndexNumpy.rechercher` respecte
exactement le même contrat que `recherche.rechercher` (voir ce module).
Limites, celles qui justifient une base vectorielle : tout est en mémoire (rien n'est
persisté), la question est comparée à TOUTES les fiches, et les filtres sont rudimentaires.
"""

import numpy as np

from .embeddings import Vectoriseur, embed_documents, formater_question


def scores_cosinus(matrice: np.ndarray, vecteur_question: np.ndarray) -> np.ndarray:
    """
    Le cosinus entre la question et chaque ligne de la matrice.

    On divise par les normes pour que la fonction reste juste même si les vecteurs
    ne sont pas de norme 1 (avec qwen3-embedding, ces divisions ne changent rien).
    """
    produits_scalaires = matrice @ vecteur_question
    normes_fiches = np.linalg.norm(matrice, axis=1)
    norme_question = np.linalg.norm(vecteur_question)
    return produits_scalaires / (normes_fiches * norme_question)


def indices_top_k(scores: np.ndarray, k: int) -> list[int]:
    """Les positions des k plus grands scores, du plus grand au plus petit."""
    ordre_croissant = np.argsort(scores)
    ordre_decroissant = ordre_croissant[::-1]
    return [int(i) for i in ordre_decroissant[:k]]


def respecte_filtres(metadonnees: dict, filtres: dict | None) -> bool:
    """Filtre d'égalité simple : {"rayon": "Boissons"} garde les fiches dont le rayon vaut "Boissons"."""
    if not filtres:
        return True
    for cle, valeur_attendue in filtres.items():
        if metadonnees.get(cle) != valeur_attendue:
            return False
    return True


class IndexNumpy:
    """Un index en mémoire : la liste des fiches et la matrice de leurs vecteurs, dans le même ordre."""

    def __init__(self, fiches: list[dict], vecteurs) -> None:
        if len(fiches) != len(vecteurs):
            raise ValueError("il faut exactement un vecteur par fiche")
        self.fiches = fiches
        self.matrice = np.array(vecteurs, dtype=float)  # forme (nombre de fiches, 1024)

    @classmethod
    def construire(cls, fiches: list[dict], vectoriser: Vectoriseur = embed_documents) -> "IndexNumpy":
        """Vectorise les fiches (sans consigne) et construit l'index."""
        textes = [fiche["texte"] for fiche in fiches]
        return cls(fiches, vectoriser(textes))

    def __len__(self) -> int:
        return len(self.fiches)

    def rechercher(self, question: str, k: int = 5, filtres: dict | None = None, *,
                   vectoriser: Vectoriseur | None = None, consigne: bool = True) -> list[dict]:
        """Même contrat que recherche.rechercher : au plus k résultats, le plus proche d'abord."""
        if not question or not question.strip():
            raise ValueError("question vide")
        if not 1 <= k <= 20:
            raise ValueError("k doit être compris entre 1 et 20")
        if len(self) == 0:
            return []
        vectoriser = vectoriser or embed_documents

        # 1. Le vecteur de la question (avec la consigne, comme pour Chroma)
        vecteur_question = np.array(vectoriser([formater_question(question, consigne)])[0])

        # 2. Le score de chaque fiche
        scores = scores_cosinus(self.matrice, vecteur_question)

        # 3. Les fiches qui respectent les filtres, triées par score décroissant
        resultats = []
        for i in indices_top_k(scores, len(scores)):
            fiche = self.fiches[i]
            if not respecte_filtres(fiche["metadonnees"], filtres):
                continue
            # Comme Chroma : une valeur inconnue (None) n'apparaît pas dans les métadonnées
            metadonnees = {cle: valeur for cle, valeur in fiche["metadonnees"].items() if valeur is not None}
            resultats.append({
                "id": fiche["id"],
                "score": round(float(scores[i]), 4),
                "texte": fiche["texte"],
                "metadonnees": metadonnees,
            })
            if len(resultats) == k:
                break
        return resultats
