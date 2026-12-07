"""
RAG « fait main » de NutriScope (TP 19) : chaque brique est écrite à la main, sans framework.

L'ordre des modules suit l'ordre du pipeline, et l'ordre des notebooks `rag/notebooks/` :

1. `fiches`      le catalogue devient des fiches texte (une par produit) ;
2. `embeddings`  un texte devient un vecteur (modèle qwen3-embedding servi par Ollama) ;
3. `index_numpy` la recherche la plus simple possible : une matrice et un produit scalaire ;
4. `indexer`     les fiches et leurs vecteurs rangés dans une base vectorielle (Chroma) ;
5. `recherche`   `rechercher(question, k)` : les k fiches les plus proches d'une question ;
6. `evaluation`  la mesure : la bonne fiche est-elle dans le top k ? (hit@k, MRR) ;
7. `generation`  le modèle de langage répond à partir des fiches trouvées, en citant ses sources.

Au TP suivant, LangChain remplacera ces briques une par une : on saura ce qu'il fait à notre place.
"""
