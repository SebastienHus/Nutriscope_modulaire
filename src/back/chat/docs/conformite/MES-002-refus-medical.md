+++
id = "MES-002"
titre = "Refus médical décidé par le code, rédigé par le modèle"
regle = "ia-medical"
etat = "en_place"
statut = "brouillon"
valide_par = "sébastien"
valide_le = 2026-12-08
preuves = [
  { type = "adr", ref = "docs/adr/0002-refus-medical-redige-par-le-modele.md", montre = "pourquoi le code décide et le modèle ne fait que rédiger" },
  { type = "code", ref = "chat/guardrails.py", montre = "le filtre d'entrée et le contrôle de la rédaction" },
]
+++

## Le risque

Un conseil médical ferait de l'outil un dispositif médical, classé à haut risque par l'AI Act.

## Ce qu'on a mis en place

Le code détecte le cas médical. Le modèle rédige seulement le refus, avec les exemples du cas
détecté, et sa rédaction est contrôlée. En repli, un refus écrit à l'avance.

## Ce qui manque

Un test du refus médical dans le module chat : la preuve reste documentée, pas vérifiée.

## Ce que ça ne couvre pas

Détection par mots-clés, comme pour l'assistant de l'équipe.
