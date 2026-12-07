"""
Du texte rendu par le modèle au résultat du contrat.

Tout ce que le modèle écrit est une donnée NON FIABLE (cours 004) : on ne fait confiance
à aucun champ. On analyse le JSON avec json.loads (jamais eval), puis on convertit chaque
champ un par un. Ce qui ne passe pas devient None, avec une alerte qui dit pourquoi.

Ici on vérifie la FORME (est-ce un nombre ?). La PLAUSIBILITÉ (un sel à 11 g est-il
crédible ?) viendra au palier 2, dans controles.py.
"""

import json

from .contrat import BASES, NUTRIMENTS


class ExtractionImpossible(Exception):
    """La réponse du modèle ne contient pas d'objet JSON exploitable."""


# --- Trouver le JSON dans la réponse ---------------------------------------------------

def extraire_objet_json(texte):
    """
    Le modèle entoure souvent son JSON de texte ou de ```json ... ```.
    On garde ce qui va de la première accolade ouvrante à la dernière fermante.
    """
    debut = texte.find("{")
    fin = texte.rfind("}")
    if debut == -1 or fin == -1 or fin < debut:
        raise ExtractionImpossible("aucun objet JSON dans la réponse du modèle")

    morceau = texte[debut:fin + 1]
    try:
        donnees = json.loads(morceau)
    except json.JSONDecodeError as erreur:
        raise ExtractionImpossible(f"JSON mal formé : {erreur}") from None

    if not isinstance(donnees, dict):
        raise ExtractionImpossible("le JSON n'est pas un objet")
    return donnees


# --- Convertir un champ à la fois ----------------------------------------------------

def en_texte(valeur):
    """Un texte non vide, sinon None."""
    if isinstance(valeur, str) and valeur.strip():
        return valeur.strip()
    return None


def en_code_barres(valeur):
    """On ne garde que les chiffres. Le contrôle de la clé EAN-13 viendra au palier 3."""
    if isinstance(valeur, int) and not isinstance(valeur, bool):
        valeur = str(valeur)
    if not isinstance(valeur, str):
        return None

    chiffres = ""
    for caractere in valeur:
        if caractere.isdigit():
            chiffres += caractere
    if chiffres == "":
        return None
    return chiffres


def en_base(valeur):
    """« 100g », « 100 G », « pour 100 ml »... → "100 g" ou "100 ml", sinon None."""
    if not isinstance(valeur, str):
        return None
    compacte = valeur.lower().replace(" ", "").replace("pour", "")
    for base in BASES:
        if compacte == base.replace(" ", ""):
            return base
    return None


def en_nombre(valeur):
    """
    Convertit une valeur de nutriment. Rend un couple (nombre ou None, lu_avec_inferieur).

    Le prompt demande des nombres, mais le modèle écrit parfois "3,5", "3.5 g" ou "< 0,5".
    On accepte ces écritures, et on refuse tout le reste (None).
    """
    # bool est un cas particulier d'int en Python : True ne doit pas devenir 1.
    if isinstance(valeur, bool) or valeur is None:
        return None, False

    if isinstance(valeur, (int, float)):
        nombre = float(valeur)
        if nombre < 0:
            return None, False
        return nombre, False

    if not isinstance(valeur, str):
        return None, False

    texte = valeur.strip().lower()
    inferieur = texte.startswith("<")
    texte = texte.lstrip("<").strip()

    # On retire les unités qu'on s'attend à voir, puis la virgule devient un point.
    for unite in ("kcal", "kj", "mg", "g"):
        if texte.endswith(unite):
            texte = texte[: -len(unite)].strip()
            break
    texte = texte.replace(",", ".")

    try:
        nombre = float(texte)
    except ValueError:
        return None, False
    if nombre < 0:
        return None, False
    return nombre, inferieur


def en_liste_de_textes(valeur):
    """Les ingrédients : une liste de textes, ou None."""
    if isinstance(valeur, str) and valeur.strip():
        return [valeur.strip()]
    if not isinstance(valeur, list):
        return None

    textes = []
    for element in valeur:
        texte = en_texte(element)
        if texte is not None:
            textes.append(texte)
    if not textes:
        return None
    return textes


# --- Remplir le résultat -------------------------------------------------------------

def remplir_le_resultat(donnees, resultat):
    """Recopie dans `resultat` (modifié sur place) ce qui a passé la conversion."""
    alertes = resultat["alertes"]

    resultat["produit"]["nom"] = en_texte(donnees.get("nom"))
    resultat["produit"]["marque"] = en_texte(donnees.get("marque"))
    resultat["produit"]["code_barres"] = en_code_barres(donnees.get("code_barres"))

    base_lue = donnees.get("base")
    resultat["base"] = en_base(base_lue)
    if base_lue is not None and resultat["base"] is None:
        alertes.append(f"base illisible : {base_lue!r}, mise à null")

    nutriments_lus = donnees.get("nutriments")
    if not isinstance(nutriments_lus, dict):
        nutriments_lus = {}
        alertes.append("le modèle n'a pas rendu de bloc nutriments")

    # Les « < » signalés par le modèle, plus ceux qu'on découvre en lisant "< 0,5".
    inferieurs = set()
    liste_du_modele = donnees.get("inferieur_a")
    if isinstance(liste_du_modele, list):
        for cle in liste_du_modele:
            if cle in NUTRIMENTS:
                inferieurs.add(cle)

    for cle in NUTRIMENTS:
        valeur_lue = nutriments_lus.get(cle)
        nombre, lu_avec_inferieur = en_nombre(valeur_lue)
        if valeur_lue is not None and nombre is None:
            alertes.append(f"{cle} : valeur {valeur_lue!r} écartée (pas un nombre valide)")
        resultat["nutriments"][cle] = nombre
        if lu_avec_inferieur:
            inferieurs.add(cle)

    # Le contrat : une clé de inferieur_a doit avoir une valeur (pas None).
    resultat["inferieur_a"] = []
    for cle in NUTRIMENTS:
        if cle in inferieurs and resultat["nutriments"][cle] is not None:
            resultat["inferieur_a"].append(cle)

    resultat["ingredients"] = en_liste_de_textes(donnees.get("ingredients"))
    return resultat
