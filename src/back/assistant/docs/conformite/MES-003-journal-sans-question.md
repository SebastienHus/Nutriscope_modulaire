+++
id = "MES-003"
titre = "Le journal de l'assistant ne garde pas le texte des questions"
regle = "min"
composants = ["produits"]
etat = "en_place"
statut = "brouillon"
valide_par = "sébastien"
valide_le = 2026-12-08
preuves = [
  { type = "code", ref = "nutriscope/assistant/journal.py", montre = "exchange_record : les champs écrits, dont longueur_question et jamais la question" },
]
+++

## Le risque

Un utilisateur peut écrire des informations personnelles ou de santé dans sa question. Garder ce
texte dans les journaux reviendrait à stocker des données de santé sans base légale.

## Ce qu'on a mis en place

Le journal écrit une ligne par échange avec les mesures utiles (outils appelés, latence, jetons,
coût, issue) et seulement la longueur de la question.

## Ce qui manque

Le test qui fait foi : vérifier qu'aucun champ du journal ne contient le texte de la question.
Les tests actuels vérifient qu'on journalise, pas ce qu'on ne journalise pas.

## Ce que ça ne couvre pas

Seulement ce journal : les journaux d'accès du serveur web restent à vérifier.
