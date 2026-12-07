"""
Étape 2 du RAG : transformer un texte en vecteur (un « embedding »). Repris du kit TP 19.

Un embedding est une liste de nombres (ici 1 024) qui résume le sens d'un texte. Deux textes
qui parlent de la même chose donnent des vecteurs qui pointent dans la même direction.

Le modèle d'embeddings tourne en local, dans Ollama (API compatible OpenAI), comme le LLM
du TP 18. Règle d'or : un index n'a de sens qu'avec le modèle qui l'a construit. Les fiches
et les questions doivent passer par le MÊME modèle ; changer de modèle, c'est tout réindexer.

Variables d'environnement (facultatives, valeurs par défaut ci-dessous) :
    NUTRISCOPE_EMBED_BASE_URL      http://localhost:11434/v1
    NUTRISCOPE_EMBED_API_KEY       ollama
    NUTRISCOPE_MODELE_EMBEDDINGS   qwen3-embedding:0.6b
"""

import os
from collections.abc import Callable, Sequence

from dotenv import load_dotenv
from openai import OpenAI

from .chemins import RACINE_DEPOT

# Le .env de la racine, comme l'assistant du TP 18 ; une variable déjà définie garde la priorité
load_dotenv(RACINE_DEPOT / ".env", override=False)

MODELE = os.environ.get("NUTRISCOPE_MODELE_EMBEDDINGS", "qwen3-embedding:0.6b")
DIMENSION = 1024  # taille des vecteurs de qwen3-embedding:0.6b
TAILLE_LOT = 64   # nombre de textes envoyés en un seul appel au serveur

# qwen3-embedding attend une consigne devant la QUESTION, et rien devant les DOCUMENTS.
# La fiche du modèle conseille de l'écrire en anglais, même pour des questions en français.
CONSIGNE = "Given a question about food products or nutrition, retrieve the passage that answers it"

# Le « type » d'une fonction de vectorisation : une liste de textes → une liste de vecteurs.
# Les tests remplacent le vrai modèle par un faux qui respecte ce même type.
Vectoriseur = Callable[[Sequence[str]], list[list[float]]]

_client = None  # créé au premier appel, puis réutilisé


def creer_client_embeddings() -> OpenAI:
    """Le même client OpenAI que l'assistant du TP 18, mais pointé sur le serveur d'embeddings."""
    return OpenAI(
        base_url=os.environ.get("NUTRISCOPE_EMBED_BASE_URL", "http://localhost:11434/v1"),
        api_key=os.environ.get("NUTRISCOPE_EMBED_API_KEY", "ollama"),  # Ollama l'exige sans la vérifier
    )


def client_par_defaut() -> OpenAI:
    global _client
    if _client is None:
        _client = creer_client_embeddings()
    return _client


def embed_documents(textes: Sequence[str], client: OpenAI | None = None) -> list[list[float]]:
    """
    Un vecteur par texte, dans le même ordre que les textes. Aucune consigne n'est ajoutée.

    Les textes partent par lots de TAILLE_LOT : un appel par lot plutôt qu'un appel par texte,
    c'est beaucoup plus rapide (moins d'allers-retours avec le serveur).
    """
    client = client or client_par_defaut()
    textes = list(textes)
    vecteurs = []

    for debut in range(0, len(textes), TAILLE_LOT):
        lot = textes[debut:debut + TAILLE_LOT]
        reponse = client.embeddings.create(model=MODELE, input=lot)

        # Le serveur rend un objet par texte, avec sa position d'origine (index).
        # On les remet dans l'ordre par sécurité, avant de garder seulement les vecteurs.
        donnees_triees = sorted(reponse.data, key=lambda donnee: donnee.index)
        for donnee in donnees_triees:
            vecteurs.append(list(donnee.embedding))

    return vecteurs


def formater_question(question: str, consigne: bool = True) -> str:
    """Le texte réellement vectorisé pour une question : la consigne, puis la question."""
    if not consigne:
        return question
    return f"Instruct: {CONSIGNE}\nQuery:{question}"


def embed_question(question: str, consigne: bool = True, client: OpenAI | None = None) -> list[float]:
    """Le vecteur d'une question (avec la consigne par défaut)."""
    texte = formater_question(question, consigne)
    return embed_documents([texte], client=client)[0]
