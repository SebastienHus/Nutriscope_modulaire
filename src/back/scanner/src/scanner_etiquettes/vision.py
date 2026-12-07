"""
L'appel au modèle de vision.

Ce fichier ne fait qu'une chose : envoyer « consigne + image » et rapporter la réponse
brute avec ce qu'elle a coûté. Il ne cherche pas à comprendre la réponse : c'est le rôle
d'extraction.py.

Réglages, lus dans l'environnement (rien d'écrit en dur, comme pour l'assistant NutriScope) :
    VISION_URL     adresse compatible OpenAI   (défaut : Ollama local)
    VISION_MODELE  nom du modèle               (défaut : qwen3-vl:8b-instruct)
    VISION_CLE     clé d'API                   (défaut : "ollama", qu'Ollama ignore)

Pour passer au secours OpenRouter, il suffit de changer ces trois variables.
"""

import os
import time
from dataclasses import dataclass

from openai import OpenAI

URL_PAR_DEFAUT = "http://localhost:11434/v1"
MODELE_PAR_DEFAUT = "qwen3-vl:8b-instruct"

# Une lecture prend environ 5 s sur ce poste. Au-delà de 2 minutes, on abandonne :
# le scanner doit toujours finir par rendre un résultat.
DELAI_MAX_S = 120

# Le JSON attendu fait environ 200 tokens, plus si la liste d'ingrédients est longue.
# Le plafond évite qu'un modèle qui part en boucle nous coûte des milliers de tokens.
TOKENS_SORTIE_MAX = 1500


@dataclass
class LectureBrute:
    """Ce que le modèle a répondu, et ce que ça a coûté."""
    texte: str
    tokens_entree: int
    tokens_sortie: int
    latence_s: float


def nom_du_modele():
    return os.environ.get("VISION_MODELE", MODELE_PAR_DEFAUT)


def creer_client():
    return OpenAI(
        base_url=os.environ.get("VISION_URL", URL_PAR_DEFAUT),
        api_key=os.environ.get("VISION_CLE", "ollama"),
        timeout=DELAI_MAX_S,
        max_retries=0,   # les relances, c'est notre code qui les décide (palier 2)
    )


def construire_message(consigne, adresse_image):
    """Un message en deux morceaux : la consigne, puis l'image."""
    return [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": consigne},
                {"type": "image_url", "image_url": {"url": adresse_image}},
            ],
        }
    ]


def lire_avec_le_modele(consigne, adresse_image, client=None):
    """
    Envoie la photo au modèle et rend une LectureBrute.

    `client` permet aux tests de passer un faux client. Les erreurs réseau ou du modèle
    remontent telles quelles : c'est le workflow qui les transforme en alertes.
    """
    if client is None:
        client = creer_client()

    debut = time.perf_counter()
    reponse = client.chat.completions.create(
        model=nom_du_modele(),
        messages=construire_message(consigne, adresse_image),
        temperature=0,
        max_tokens=TOKENS_SORTIE_MAX,
    )
    latence = time.perf_counter() - debut

    texte = reponse.choices[0].message.content or ""
    usage = reponse.usage
    return LectureBrute(
        texte=texte,
        tokens_entree=usage.prompt_tokens if usage else 0,
        tokens_sortie=usage.completion_tokens if usage else 0,
        latence_s=latence,
    )
