+++
id = "MES-004"
titre = "Le crédit Open Food Facts accompagne les réponses"
regle = "odbl"
etat = "en_place"
statut = "brouillon"
valide_par = "sébastien"
valide_le = 2026-12-08
preuves = [
  { type = "code", ref = "chat/agent.py", montre = "SOURCE_CREDIT ajouté à la fin de chaque réponse" },
  { type = "code", ref = "chat/web/index.html", montre = "le pied de la page de chat cite la licence ODbL" },
]
+++

## Le risque

Diffuser des données du catalogue sans citer Open Food Facts viole la licence ODbL.

## Ce qu'on a mis en place

Chaque réponse se termine par « (Source : Open Food Facts, licence ODbL) », et la page de chat
le rappelle en pied de page.

## Ce qui manque

Un test qui vérifie que le crédit figure dans la réponse.
