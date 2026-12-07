# Module `rag/` : le RAG NutriScope, fait main (TP 19)

Un RAG écrit à la main, sans framework, brique par brique. Il prépare le passage à LangChain.
Tout ce dont le module a besoin et tout ce qu'il produit se trouve dans ce dossier.

## Points de branchement sur le reste du projet

Le module n'importe que trois choses du package `nutriscope` :

| Import | Rôle |
|---|---|
| `nutriscope.assistant.catalog.default_catalog_path` | le catalogue nettoyé, source des fiches |
| `nutriscope.assistant.config.LLMConfig` | le LLM du TP 18 (`.env` à la racine) |
| `nutriscope.assistant.guardrails` | refus médical avant le modèle, contrôle des chiffres après |

## Installation

```bash
pip install -r rag/requirements.txt         # chromadb==1.5.9, nbclient, nbformat
make ollama                                  # Ollama dans Docker + qwen3:8b
docker exec ollama ollama pull qwen3-embedding:0.6b
```

## Utilisation (depuis la racine du dépôt)

```bash
python -m rag.fiches                          # 1. fiches texte      → rag/data/corpus/fiches/
python -m rag.indexer                         # 4. index Chroma      → rag/data/index/
python -m rag.recherche "Une boisson sans sucres" --rayon Boissons
python -m rag.evaluation                      # 6. hit@5 et MRR      → rag/resultats/retrieval_fiches.csv
python -m rag.generation "Combien de sucres dans le Nutella ?"
python -m pytest rag/tests -v                 # 16 tests, sans Ollama
```

## Notebooks (`rag/notebooks/`)

| Notebook | Contenu |
|---|---|
| `00_demarche` | ce qu'on a fait, dans quel ordre, et pourquoi |
| `00_rag_complet` | **agrégateur** : exécute 01 à 07, puis fait la synthèse |
| `01_fiches` à `07_generation` | une étape par notebook |

Chaque notebook d'étape écrit ses chiffres clés dans `rag/resultats/notebooks/` ; l'agrégateur les relit.

## Organisation

```
rag/
├── chemins.py        tous les chemins du module
├── fiches.py         1. catalogue → fiches texte + métadonnées
├── embeddings.py     2. texte → vecteur (qwen3-embedding via Ollama)
├── index_numpy.py    3. recherche NumPy (repli, même contrat)
├── indexer.py        4. fiches → Chroma (upsert, rejouable)
├── recherche.py      5. rechercher(question, k, filtres)
├── evaluation.py     6. hit@k, MRR
├── generation.py     7. réponse avec sources + contrôles
├── eval/             questions de référence
├── data/             fiches et index (ignorés par git, régénérables)
├── resultats/        mesures
├── notebooks/
└── tests/
```

Données : © Open Food Facts contributors, licence ODbL.
