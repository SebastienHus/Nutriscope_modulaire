# Modules

Généré par `python -m gateway.scan` à partir des `module.toml`. Ne pas modifier à la main.

« À refaire » : un module **collectif** est le travail de l'équipe, repris tel quel ;
je le referai moi-même à terme. Un module **mixte** contient les deux.

| Module | Origine | À refaire | Type | TP | Rôle | Dépend de |
|---|---|---|---|---|---|---|
| `analyse` | collectif | oui | bibliotheque | 10, 11 | Analyse exploratoire et datastorytelling : fonctions, figures, rapport de nettoyage, notebooks | donnees |
| `assistant` | collectif | oui | bibliotheque | 18, 21, 22 | Assistant conversationnel de l'équipe (LangChain, outils, scanner d'étiquettes collectif) ; servi par produits sur POST /api/v1/assistant | donnees, produits, substitution, rag |
| `donnees` | collectif | oui | job | 1, 2, 4, 9, 12, 13 | Chargement, nettoyage, base PostgreSQL, Parquet et pipeline ; réglages communs (options) | analyse, produits, rag, assistant |
| `image` | collectif | oui | bibliotheque | 17 | Classifieur d'images : photo → rayon et confiance (modèle Keras versionné dans le module) | donnees |
| `produits` | collectif | oui | service | 4, 23 | API de l'équipe : fiche produit, Nutri-Score expliqué, substituts, et l'assistant de l'équipe | donnees, substitution, rag, assistant |
| `score` | collectif | oui | bibliotheque | 14, 15 | Prédiction du Nutri-Score (classification) : préparation, plis, métriques | donnees |
| `substitution` | collectif | oui | bibliotheque | 16 | Segmentation du catalogue et moteur de substitution | donnees |
| `cadrage` | mixte | en partie | service | 2, 5, 6, 7, 8 | Le cadrage du projet : besoin, marché, spécification, pilotage et veille, lisibles dans le front (lecture de fichiers) | - |
| `rag` | mixte | en partie | service | 19, 20 | Mon RAG : fiches, index Chroma, recherche sémantique et réponse sourcée ; emporte le RAG de l'équipe (nutriscope.rag, corpus, evaluation) | chat, donnees, produits |
| `chat` | perso | non | service | 18 | Mon assistant : catalogue DuckDB, outil chercher_produit, garde-fous, page de chat et POST /api/chat | - |
| `dossier` | perso | non | service |  | Le dossier de conformité : textes officiels découpés, règles par composant, fiches de mesure et preuves vérifiées | - |
| `labo` | perso | non | service | 29 | La vitrine des notebooks : ce qu'ils ont trouvé, lisible par un néophyte (aucun calcul, lecture de fichiers) | - |
| `scanner` | perso | non | service | 18 | Mon scanner d'étiquettes : photo → nutriments lus par un modèle de vision, au format du contrat | - |
