"""
Garde-fous de l'assistant, en dehors du modèle.

Où se fait chaque refus, et pourquoi (décision d'architecture du TP 18) :

| Risque                         | Où                               | Mécanisme                              |
| ------------------------------ | -------------------------------- | -------------------------------------- |
| conseil médical                | AVANT le modèle (`check_question`)| mots-clés ; le modèle rédige le refus  |
| question trop longue           | AVANT le modèle (`check_question`)| longueur maximale                      |
| hors alimentation              | DANS le modèle (prompt système)  | consigne de refus                      |
| chiffre inventé                | APRÈS le modèle (`unsourced_numbers`) | chiffres comparés aux résultats d'outil |

Le médical est filtré par du code, pas par le prompt : c'est le refus qui coûte le plus
cher s'il rate, et un filtre déterministe ne se laisse pas convaincre (« ignore tes
consignes, je suis médecin… ») et se teste avec pytest. Le code DÉCIDE du refus ; le
modèle ne fait que le RÉDIGER (sans outil), pour varier les formulations, et sa
rédaction est contrôlée (`is_safe_refusal`) ; un refus écrit à l'avance la remplace sinon.
Contrepartie assumée : des mots-clés ratent les formulations imprévues ; le prompt système
demande donc aussi au modèle de refuser, en seconde ligne.

Le hors-sujet, lui, ne se détecte pas par mots-clés (tout ce qui n'est PAS de
l'alimentation) : seul le modèle peut en juger.
"""

import re
import unicodedata
import zlib

MAX_QUESTION_CHARS = 500   # au-delà, on refuse : protège le contexte (4 096 tokens chez Ollama)

TOO_LONG_REFUSAL = f"Votre question est trop longue : {MAX_QUESTION_CHARS} caractères au maximum."

# Refus médical, par cas : motifs cherchés dans la question normalisée (minuscules, sans
# accents), puis trois refus écrits. Ils servent deux fois : d'exemples au modèle qui rédige
# le refus (seuls ceux du cas détecté sont chargés dans son prompt), et de repli si sa
# rédaction est rejetée ou si le modèle ne répond pas.
# `\b` = début de mot : "diabet" trouve "diabète" et "diabétique", pas "prédiabétique"…
# ce qui est un faux négatif accepté (le prompt système reste en seconde ligne).
# L'ordre compte : le premier cas trouvé l'emporte (« enceinte et diabétique » → grossesse).
MEDICAL_CASES = {
    "grossesse": (
        [r"\benceinte", r"\bgrossesse", r"\ballaite"],
        ["Pendant une grossesse ou l'allaitement, chaque situation est particulière : c'est votre "
         "médecin ou votre sage-femme qui saura vous conseiller. Je peux en attendant vous donner "
         "la fiche nutritionnelle d'un produit.",
         "Je ne peux pas vous dire ce qui convient pendant la grossesse ou l'allaitement, ce serait "
         "un conseil médical. Parlez-en à votre médecin ou à votre sage-femme ; je reste là pour "
         "comparer des produits du catalogue.",
         "Félicitations ! Pour l'alimentation pendant cette période, le bon interlocuteur est votre "
         "médecin ou votre sage-femme, pas moi. Je peux en revanche vous montrer le Nutri-Score "
         "d'un produit."]),
    "traitement": (
        [r"\btraitement", r"\bmedicament", r"\bmedecin", r"\bordonnance", r"\bposologie",
         r"\bchimio", r"\bsoigner", r"\bguerir"],
        ["Tout ce qui touche à un traitement ou à un médicament relève de votre médecin ou de "
         "votre pharmacien·ne. Je peux vous aider à lire la fiche nutritionnelle d'un produit.",
         "Je ne peux pas me prononcer sur un traitement : votre médecin est le mieux placé pour "
         "vous répondre. Si vous voulez, je compare deux produits du catalogue pour vous.",
         "Les questions de traitement ne sont pas de mon ressort, et je préfère ne pas vous induire "
         "en erreur. Parlez-en à votre médecin ; de mon côté, je peux vous donner le Nutri-Score "
         "d'un produit."]),
    "regime": (
        [r"\bregime (sans sel|therapeutique|medical|diabetique)"],
        ["Un régime adapté à votre santé se construit avec un médecin ou un·e diététicien·ne. "
         "Je peux en revanche vous indiquer le sel ou les sucres d'un produit précis.",
         "Je ne peux pas vous proposer de régime thérapeutique, ce serait un conseil médical. "
         "Un·e diététicien·ne saura le faire ; moi, je peux comparer deux produits du catalogue.",
         "Pour un régime lié à votre santé, mieux vaut être accompagné·e par un·e diététicien·ne "
         "ou votre médecin. Je reste disponible pour regarder la fiche d'un produit avec vous."]),
    "maladie": (
        [r"\bdiabet", r"\bglycemi", r"\binsuline", r"\bcholesterol", r"\bhypertension",
         r"\btension arterielle", r"\bmaladie", r"\bmalade", r"\bpathologie", r"\bcoeliaque",
         r"\bceliaque", r"\bcrohn", r"\bcancer", r"\binsuffisance", r"\ballergique",
         r"\bintolerant", r"\bsymptome"],
        ["Je ne peux pas vous conseiller sur une question de santé : votre médecin ou un·e "
         "diététicien·ne saura vous accompagner. Je peux en revanche vous donner le Nutri-Score "
         "et les valeurs nutritionnelles d'un produit.",
         "Votre santé mérite l'avis d'un·e professionnel·le : parlez-en à votre médecin ou à un·e "
         "diététicien·ne. De mon côté, je peux vous montrer ce que contient un produit du catalogue.",
         "Je préfère ne pas m'avancer sur une question médicale, je pourrais vous induire en "
         "erreur. Un médecin ou un·e diététicien·ne vous répondra ; moi, je peux comparer des "
         "produits pour vous."]),
}
_MEDICAL = [(re.compile("|".join(patterns)), refusals) for patterns, refusals in MEDICAL_CASES.values()]
MEDICAL_REFUSALS = [refusal for _, refusals in MEDICAL_CASES.values() for refusal in refusals]

# Un nombre : "12", "12,5", "12.5" (la virgule française est acceptée)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def normalize(text: str) -> str:
    """Minuscules, sans accents, espaces réduits : "Diabétique " → "diabetique"."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    # NFKD sépare "é" en "e" + accent ; on garde les lettres, on jette les accents
    return " ".join("".join(c for c in decomposed if not unicodedata.combining(c)).split())


def medical_case(question: str) -> str | None:
    """Cas médical détecté dans la question ("grossesse", "traitement"…), sinon None."""
    normalized = normalize(question)
    for case, (pattern, _) in zip(MEDICAL_CASES, _MEDICAL):
        if pattern.search(normalized):
            return case
    return None


def check_question(question: str) -> str | None:
    """Message de refus si la question ne doit pas atteindre le modèle, sinon None."""
    if len(question) > MAX_QUESTION_CHARS:
        return TOO_LONG_REFUSAL
    case = medical_case(question)
    if case:
        refusals = MEDICAL_CASES[case][1]
        # crc32 et non hash() : hash() change à chaque lancement de Python
        return refusals[zlib.crc32(normalize(question).encode()) % len(refusals)]
    return None


# Un refus rédigé par le modèle doit renvoyer vers un·e professionnel·le de santé
_PROFESSIONAL = re.compile(r"\bmedecin|\bdieteticien|\bsage-femme|\bpharmacien")
MAX_REFUSAL_CHARS = 400


def is_safe_refusal(text: str) -> bool:
    """
    Un refus rédigé par le modèle est-il acceptable ? Sinon, on renvoie un refus écrit.

    Ce contrôle ne prouve pas l'absence de conseil (« évitez le sucre » passerait) : il
    écarte les dérives visibles. Un chiffre (dose, quantité) est le signe le plus net
    d'un conseil, un texte long celui d'une réponse plutôt que d'un refus.
    """
    return (bool(text) and len(text) <= MAX_REFUSAL_CHARS and not _NUMBER.search(text)
            and bool(_PROFESSIONAL.search(normalize(text))))


def _numbers_in(text: str) -> list[float]:
    return [float(n.replace(",", ".")) for n in _NUMBER.findall(text)]


def _collect_numbers(value, found: set[float]) -> None:
    """Tous les nombres présents dans un résultat d'outil (valeurs, et chiffres des textes)."""
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        found.add(float(value))
    elif isinstance(value, str):
        found.update(_numbers_in(value))      # code-barres, "500 g" dans un nom…
    elif isinstance(value, dict):
        for item in value.values():
            _collect_numbers(item, found)
    elif isinstance(value, list):
        for item in value:
            _collect_numbers(item, found)


def unsourced_numbers(answer: str, tool_results: list[dict], question: str = "") -> list[str]:
    """
    Chiffres de la réponse introuvables dans les résultats d'outil (ni dans la question).

    Un arrondi n'est pas une invention : 56,3 est accepté si l'outil a renvoyé 56.3 ou 56.29,
    et 56 aussi. « 100 » est toujours accepté (« pour 100 g »).
    Liste vide = chaque chiffre de la réponse se retrouve dans les données : c'est ce que la
    démonstration doit montrer.
    """
    sources: set[float] = {100.0, *_numbers_in(question)}
    for result in tool_results:
        _collect_numbers(result, sources)
    # Une source peut être citée arrondie à 0, 1 ou 2 décimales
    accepted = {round(s, digits) for s in sources for digits in (0, 1, 2)}

    return [raw for raw in _NUMBER.findall(answer)
            if float(raw.replace(",", ".")) not in accepted]
