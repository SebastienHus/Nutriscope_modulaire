"""
Préparer l'image pour le modèle de vision.

Le modèle ne peut pas ouvrir un fichier de notre disque : on met l'image DANS le message,
sous forme de texte (base64), dans une adresse « data: ».

On vérifie aussi que c'est bien une image avant de l'envoyer. Un appel au modèle coûte
environ 1 000 tokens et 5 secondes : autant ne pas les payer pour un fichier cassé.
"""

import base64
import io
from pathlib import Path

from PIL import Image, UnidentifiedImageError

# Format détecté par Pillow → type à écrire dans l'adresse data:
TYPES_MIME = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
}


class ImageInvalide(Exception):
    """L'entrée n'est pas une image qu'on sait envoyer au modèle."""


def lire_les_octets(image):
    """Le contrat accepte un chemin (texte ou Path) ou directement les octets."""
    if isinstance(image, bytes):
        return image

    if isinstance(image, (str, Path)):
        chemin = Path(image)
        if not chemin.is_file():
            raise ImageInvalide(f"fichier introuvable : {chemin}")
        return chemin.read_bytes()

    raise ImageInvalide(f"type d'entrée non pris en charge : {type(image).__name__}")


def detecter_le_format(octets):
    """Demande à Pillow quel est le format. S'il ne reconnaît rien, ce n'est pas une image."""
    try:
        with Image.open(io.BytesIO(octets)) as photo:
            photo.verify()   # contrôle que le fichier n'est pas tronqué ou abîmé
            format_image = photo.format
    except (UnidentifiedImageError, OSError, SyntaxError) as erreur:
        raise ImageInvalide(f"ce n'est pas une image lisible ({erreur})") from None

    if format_image not in TYPES_MIME:
        raise ImageInvalide(f"format d'image non pris en charge : {format_image}")
    return format_image


def preparer_image(image):
    """
    Chemin ou octets → adresse « data:<type>;base64,<texte> » prête pour le message.

    Lève ImageInvalide si l'entrée n'est pas une image utilisable.
    """
    octets = lire_les_octets(image)
    format_image = detecter_le_format(octets)

    texte_base64 = base64.b64encode(octets).decode("ascii")
    return f"data:{TYPES_MIME[format_image]};base64,{texte_base64}"
