"""
Le workflow du scanner : l'enchaînement des étapes, écrit dans notre code.

C'est un workflow et pas un agent : le modèle de vision lit la photo, mais c'est ce
fichier qui décide de la suite. Chaque étape et chaque branchement se lisent ici.

Palier 1 :   préparer l'image → lire avec le modèle → extraire le JSON → donner le statut

Règle d'or du contrat : le scanner ne lève JAMAIS d'exception. Chaque étape qui peut
échouer est protégée, et l'échec devient une alerte dans un résultat conforme.
"""

import time

from .consigne import CONSIGNE_LECTURE
from .contrat import STATUT_ILLISIBLE, STATUT_NON_VERIFIE, quelque_chose_a_ete_lu, resultat_vide
from .extraction import ExtractionImpossible, extraire_objet_json, remplir_le_resultat
from .image import ImageInvalide, preparer_image
from .vision import lire_avec_le_modele


def ajouter_les_mesures(resultat, lecture):
    """On additionne : au palier 2 (relances) et 4 (vote), il y aura plusieurs appels."""
    mesures = resultat["mesures"]
    mesures["appels_modele"] += 1
    mesures["tokens_entree"] += lecture.tokens_entree
    mesures["tokens_sortie"] += lecture.tokens_sortie


def donner_le_statut(resultat):
    """
    Sans catalogue (avant le palier 3), rien n'est recoupé :
    - quelque chose a été lu → non_verifie
    - rien du tout          → illisible
    """
    if quelque_chose_a_ete_lu(resultat):
        resultat["statut"] = STATUT_NON_VERIFIE
    else:
        resultat["statut"] = STATUT_ILLISIBLE
        if not resultat["alertes"]:
            resultat["alertes"].append("aucun produit identifié et aucune valeur lue")


def derouler_les_etapes(image, resultat, client):
    """Les étapes dans l'ordre. Chaque échec prévu s'arrête proprement avec une alerte."""

    # Étape 1 : l'image. Une fausse image s'arrête ici, sans appel au modèle (0 token).
    try:
        adresse_image = preparer_image(image)
    except ImageInvalide as erreur:
        resultat["alertes"].append(f"image refusée : {erreur}")
        return

    # Étape 2 : la lecture par le modèle de vision.
    try:
        lecture = lire_avec_le_modele(CONSIGNE_LECTURE, adresse_image, client=client)
    except Exception as erreur:   # réseau, modèle absent, délai dépassé...
        resultat["alertes"].append(f"modèle de vision injoignable : {type(erreur).__name__}: {erreur}")
        return
    ajouter_les_mesures(resultat, lecture)

    # Étape 3 : le JSON. Une réponse sans JSON exploitable n'apporte rien.
    try:
        donnees = extraire_objet_json(lecture.texte)
    except ExtractionImpossible as erreur:
        resultat["alertes"].append(f"lecture inexploitable : {erreur}")
        return

    # Étape 4 : recopier ce qui a passé la conversion.
    remplir_le_resultat(donnees, resultat)


def scanner_etiquette(image, client=None):
    """
    Lit la photo d'une étiquette et rend le dictionnaire du contrat.

    image  : chemin du fichier (texte ou Path) ou octets de l'image
    client : client compatible OpenAI ; None = celui défini par VISION_URL (Ollama par défaut).
             Les tests passent ici un faux client.
    """
    debut = time.perf_counter()
    resultat = resultat_vide()

    try:
        derouler_les_etapes(image, resultat, client)
    except Exception as erreur:
        # Filet de sécurité : une erreur qu'on n'avait pas prévue. On repart d'un
        # résultat vide (il est peut-être à moitié rempli) mais on garde les mesures.
        mesures = resultat["mesures"]
        resultat = resultat_vide()
        resultat["mesures"] = mesures
        resultat["alertes"].append(f"erreur inattendue : {type(erreur).__name__}: {erreur}")

    donner_le_statut(resultat)
    resultat["mesures"]["latence_s"] = round(time.perf_counter() - debut, 2)
    return resultat
