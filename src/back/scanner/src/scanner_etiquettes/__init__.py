"""
Scanner d'étiquettes NutriScope.

Une seule fonction est exposée au reste du monde : `scanner_etiquette(image)`.
Elle reçoit une photo d'étiquette et rend un dictionnaire de forme imposée
(voir le README du module, section « Le contrat »).

Le code est découpé en un fichier par idée. Ils arrivent palier après palier :

    contrat.py        la forme du résultat, et un résultat vide toujours valide   (palier 1)
    image.py          un chemin ou des octets → une adresse data: pour le modèle  (palier 1)
    consigne.py       le prompt envoyé avec la photo                              (palier 1)
    vision.py         l'appel au modèle de vision, avec ses mesures               (palier 1)
    extraction.py     le texte rendu par le modèle → un dictionnaire              (palier 1)
    workflow.py       l'enchaînement des étapes, lisible d'un seul coup d'œil     (palier 1)
    controles.py      vérifier la lecture : plausible, cohérente, rien d'inventé  (palier 2)
    ean.py            vérifier la clé de contrôle d'un code-barres EAN-13         (palier 3)
    catalogue_lot.py  un petit catalogue lu dans data/catalogue_off_lot.csv       (palier 3)
    aiguillage.py     retrouver le produit dans un catalogue, lister les écarts   (palier 3)
    vote.py           combiner plusieurs lectures champ par champ                 (palier 4)
    redaction.py      répondre à une question sans inventer de chiffre            (palier 5)
"""

from .workflow import scanner_etiquette

__all__ = ["scanner_etiquette"]
