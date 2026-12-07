"""
Palier 0 — premier contact avec le modèle de vision.

But : lire UNE photo « à la main », sans workflow, et noter ce que ça coûte
(latence et tokens). Ces deux chiffres dimensionnent toute la suite de l'atelier.

Lancer depuis le dossier scanner/ :

    python essais/palier0_premier_contact.py
    python essais/palier0_premier_contact.py --taille 800
    python essais/palier0_premier_contact.py --photo data/photos/02_7622210449283_etiquette.jpg

Le code suit les quatre étapes du README de l'atelier (encadré 1).
"""

import argparse
import base64
import io
import time
from pathlib import Path

from openai import OpenAI
from PIL import Image

# Ollama tourne dans Docker et parle le même langage que l'API d'OpenAI.
# La clé est ignorée par Ollama, mais le client en exige une.
ADRESSE_OLLAMA = "http://localhost:11434/v1"
MODELE_VISION = "qwen3-vl:8b-instruct"   # bien « -instruct » : la variante qui ne réfléchit pas

PHOTO_PAR_DEFAUT = "data/photos/10_3608580065340_etiquette.jpg"
CONSIGNE = "Recopie le tableau nutritionnel de cette photo."


def lire_les_octets(chemin_photo, taille_max):
    """Étape 1 : lire l'image. Si une taille est donnée, on la réduit d'abord."""
    if taille_max is None:
        return Path(chemin_photo).read_bytes()

    # Réduction avec Pillow : thumbnail garde les proportions,
    # le plus grand côté fera au plus `taille_max` pixels.
    image = Image.open(chemin_photo)
    image.thumbnail((taille_max, taille_max))

    # On réenregistre en JPEG, mais en mémoire (pas de fichier sur le disque).
    tampon = io.BytesIO()
    image.convert("RGB").save(tampon, format="JPEG")
    return tampon.getvalue()


def construire_adresse_data(octets):
    """Étapes 2 et 3 : les octets deviennent du texte base64, puis une adresse data:."""
    texte_base64 = base64.b64encode(octets).decode("ascii")
    return f"data:image/jpeg;base64,{texte_base64}"


def construire_message(adresse_image):
    """Étape 4 : un message en deux morceaux, la consigne puis l'image."""
    return [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": CONSIGNE},
                {"type": "image_url", "image_url": {"url": adresse_image}},
            ],
        }
    ]


def taille_en_pixels(octets):
    """Pour le compte rendu : largeur × hauteur de l'image réellement envoyée."""
    image = Image.open(io.BytesIO(octets))
    return image.size


def main():
    parametres = argparse.ArgumentParser(description="Palier 0 : lire une photo d'étiquette")
    parametres.add_argument("--photo", default=PHOTO_PAR_DEFAUT)
    parametres.add_argument("--taille", type=int, default=None,
                            help="réduire l'image à ce nombre de pixels (plus grand côté)")
    arguments = parametres.parse_args()

    client = OpenAI(base_url=ADRESSE_OLLAMA, api_key="ollama")

    octets = lire_les_octets(arguments.photo, arguments.taille)
    largeur, hauteur = taille_en_pixels(octets)
    messages = construire_message(construire_adresse_data(octets))

    print(f"Photo : {arguments.photo}")
    print(f"Envoyée en {largeur} × {hauteur} px ({len(octets) // 1024} Ko)")
    print(f"Modèle : {MODELE_VISION}")
    print("-" * 60)

    # On chronomètre uniquement l'appel au modèle.
    debut = time.perf_counter()
    reponse = client.chat.completions.create(
        model=MODELE_VISION, messages=messages, temperature=0
    )
    duree = time.perf_counter() - debut

    print(reponse.choices[0].message.content)
    print("-" * 60)
    print(f"Latence : {duree:.1f} s")
    print(f"Tokens en entrée : {reponse.usage.prompt_tokens}  (surtout l'image)")
    print(f"Tokens en sortie : {reponse.usage.completion_tokens}")


if __name__ == "__main__":
    main()
