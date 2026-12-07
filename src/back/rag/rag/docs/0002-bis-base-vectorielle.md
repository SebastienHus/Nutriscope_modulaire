# ADR 0002 bis — Chroma comme base vectorielle du RAG

Date : 27/11/2026 · Statut : acceptée

## Contexte
Le RAG (TP 19) doit retrouver les fiches produits les plus proches d'une question parmi 3 002 fiches (1 024 dimensions, qwen3-embedding:0.6b). Il faut que les vecteurs soient persistés, que la recherche puisse être filtrée (rayon, Nutri-Score), qu'on puisse réindexer sans doublon, et que tout tourne en local sur le poste.

## Options
- **NumPy** (fait à l'étape 3) : une matrice et un produit scalaire. Rien n'est persisté, pas de filtre, la question est comparée à toutes les fiches.
- **FAISS** : un index très rapide, mais qui ne stocke ni les textes ni les métadonnées.
- **Chroma 1.5.9** : base embarquée en Python, persistance sur disque, filtres `where`, `upsert`.
- **Qdrant** : filtres riches et recherche hybride native, mais il faut faire tourner un serveur.
- **Pinecone** : service cloud géré ; les données quittent le poste (RGPD) et il devient payant au-delà de l'offre gratuite.

## Décision
Chroma 1.5.9, avec le réglage commun de la promo : `space: cosine` et `embedding_function=None` (nous fournissons nos vecteurs). Il démarre en une ligne, garde textes, vecteurs et métadonnées au même endroit (`rag/data/index/`), et `rechercher()` masque son API : on peut en changer sans toucher au reste.
Mesure sur cet index : 3 002 fiches indexées en 96 s ; hit@5 = 10/14, MRR = 0,774.

## Conséquences
- **Positives** : indexation rejouable (`upsert`), aucune donnée hors du poste, repli NumPy possible derrière le même contrat.
- **Négatives** : pas de recherche hybride native, alors que le code-barres seul échoue (0/2) et que la recherche lexicale est justement le correctif. Il faudra la coder à côté, ou passer à Qdrant. La base est embarquée et ne se partage pas entre plusieurs processus comme un serveur le ferait. L'index est lié à la version 1.5.9 et à notre modèle d'embeddings : changer l'un des deux impose de tout réindexer.
