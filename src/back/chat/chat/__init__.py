"""
Assistant conversationnel NutriScope (TP 18) : répond sur les produits à partir du catalogue.

Modules, du plus bas au plus haut :
- `catalog` : catalogue nettoyé chargé en mémoire (DuckDB), recherche par nom ou code ;
- `tools` : l'outil `chercher_produit` (contrat commun), sa déclaration et ses contrôles ;
- `guardrails` : refus avant le modèle (médical), contrôle des chiffres après ;
- `config` : modèle et fournisseur lus dans `.env` ;
- `agent` : la boucle bornée modèle ⇄ outils ;
- `api` : la page de chat et la route `POST /api/chat`.

    python -m nutriscope.assistant                      # serveur web, http://localhost:8000
    python -m nutriscope.assistant "Nutri-Score du Nutella ?"   # une question, avec la trace

Données : © Open Food Facts contributors — ODbL.
"""
