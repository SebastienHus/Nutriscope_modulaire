+++
id = "MES-006"
titre = "Les performances et les erreurs du prédicteur sont mesurées et écrites"
regle = "ia-limites"
etat = "en_place"
statut = "brouillon"
valide_par = "sébastien"
valide_le = 2026-12-08
preuves = [
  { type = "doc", ref = "docs/limites_nutriscore.md", montre = "F1 macro, erreurs par écart de grade, ce que le modèle rate" },
  { type = "adr", ref = "docs/adr/ADR-001-modele-nutriscore.md", montre = "le choix du modèle" },
  { type = "test", ref = "tests/test_classification.py::test_nutriscore_score_cannot_come_back_as_a_feature", montre = "la cible ne fuit pas dans les variables : les mesures sont honnêtes" },
]
+++

## Le risque

Un prédicteur dont on ne connaît pas les erreurs peut afficher un mauvais Nutri-Score sans que
personne ne le sache.

## Ce qu'on a mis en place

Les performances sont mesurées sur un test ouvert une seule fois, après le choix du modèle.
Les erreurs sont décrites : presque toujours à un cran du bon grade.
