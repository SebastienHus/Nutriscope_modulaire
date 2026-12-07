"""
La forme du résultat du scanner : le seul contrat imposé par l'atelier.

Pourquoi un fichier rien que pour ça : le résultat est lu par les outils de mesure,
puis par l'assistant NutriScope, puis par l'application. Si chaque morceau du code
fabriquait son propre dictionnaire, on finirait par oublier une clé quelque part.
Ici, on part toujours d'un résultat vide mais déjà valide, et on le remplit.
"""

# Les 9 nutriments du contrat, dans l'ordre de l'étiquette.
NUTRIMENTS = ("kj", "kcal", "lipides", "satures", "glucides", "sucres", "fibres", "proteines", "sel")

# Les seules bases permises. On recopie celle de l'étiquette, on ne convertit jamais.
BASES = ("100 g", "100 ml")

STATUT_VERIFIE = "verifie"          # retrouvé sans ambiguïté dans le catalogue (palier 3)
STATUT_NON_VERIFIE = "non_verifie"  # quelque chose a été lu, mais rien n'est recoupé
STATUT_ILLISIBLE = "illisible"      # aucun produit identifié et aucune valeur lue


def nutriments_vides():
    """Les 9 nutriments à None : « pas lu », ce qui n'est pas la même chose que 0."""
    nutriments = {}
    for cle in NUTRIMENTS:
        nutriments[cle] = None
    return nutriments


def resultat_vide():
    """
    Un résultat conforme au contrat, où rien n'a encore été lu.

    C'est ce qu'on rend quand tout échoue (fausse image, modèle injoignable...) :
    même dans ce cas, le contrat est respecté.
    """
    return {
        "statut": STATUT_ILLISIBLE,
        "produit": {"nom": None, "marque": None, "code_barres": None},
        "base": None,
        "nutriments": nutriments_vides(),
        "inferieur_a": [],
        "ingredients": None,
        "fiche_catalogue": None,
        "ecarts": [],
        "alertes": [],
        "mesures": {
            "appels_modele": 0,
            "latence_s": 0.0,
            "tokens_entree": 0,
            "tokens_sortie": 0,
        },
    }


def quelque_chose_a_ete_lu(resultat):
    """Vrai si au moins un nutriment ou une info produit a été lu."""
    for valeur in resultat["nutriments"].values():
        if valeur is not None:
            return True
    for valeur in resultat["produit"].values():
        if valeur is not None:
            return True
    return False
