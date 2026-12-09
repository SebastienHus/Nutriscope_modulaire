+++
id = "MES-001"
titre = "Les questions médicales sont refusées par le code"
regle = "ia-medical"
composants = ["produits"]   # l'assistant de l'équipe est servi par le module produits
etat = "en_place"
statut = "brouillon"
valide_par = "sébastien"
valide_le = 2026-12-08
preuves = [
  { type = "test", ref = "tests/test_assistant.py::test_medical_questions_are_refused_in_code", montre = "des questions médicales types sont refusées" },
  { type = "test", ref = "tests/test_assistant.py::test_food_questions_pass_the_medical_filter", montre = "les questions alimentaires ne sont pas bloquées à tort" },
  { type = "test", ref = "tests/test_assistant.py::test_medical_refusal_does_not_call_the_model", montre = "le refus ne fait aucun appel au modèle" },
  { type = "code", ref = "nutriscope/assistant/guards.py", montre = "le filtre : medical_refusal et MEDICAL_PATTERNS" },
]
liees = [
  { type = "adr", ref = "../chat/docs/adr/0002-refus-medical-redige-par-le-modele.md", montre = "le même principe dans le module chat" },
]
+++

## Le risque

Si l'assistant répondait à « puis-je manger ça avec mon traitement ? », il donnerait un conseil
médical. L'outil tomberait alors sous le règlement sur les dispositifs médicaux, et l'AI Act le
classerait à haut risque, avec des obligations hors de portée du projet.

## Ce qu'on a mis en place

Avant tout appel au modèle, un filtre déterministe reconnaît les questions médicales (pathologie,
traitement, grossesse, régime thérapeutique…) et renvoie un refus écrit à l'avance. Le modèle n'est
jamais appelé pour ces questions : il ne peut donc pas être convaincu de répondre.

## Ce que ça ne couvre pas

La détection repose sur des mots-clés : une question médicale formulée autrement peut passer.
Le hors-sujet, impossible à lister, reste confié au modèle.
