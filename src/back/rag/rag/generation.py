"""
Étape 7 du RAG : générer une réponse à partir des fiches trouvées, en citant ses sources.

C'est le « G » de RAG (Retrieval-Augmented Generation) :
1. Retrieval  : `rechercher(question, k)` trouve les k fiches les plus proches ;
2. Augmented  : on colle ces fiches dans le prompt, comme des extraits numérotés ;
3. Generation : le modèle de langage (qwen3:8b, celui du TP 18) répond à partir de ces
   extraits seulement, et cite l'identifiant de chaque fiche utilisée : [fiche:<code>].

Avant tout, le filtre d'entrée du TP 18 (`check_question`) : une question médicale est
refusée par le code, sans recherche ni appel au modèle.

Après, comme au TP 18, on ne fait pas confiance au modèle sur parole. Deux contrôles par code :
- chaque citation doit désigner une fiche réellement fournie (sinon : source inventée) ;
- chaque chiffre de la réponse doit se trouver dans les extraits (sinon : valeur inventée).

Différence avec l'assistant du TP 18 : ici, pas d'appel d'outil. C'est notre code qui
cherche, AVANT d'appeler le modèle ; le modèle ne décide de rien, il rédige.

Usage : python -m rag.generation "Combien de sucres dans le Nutella ?"
"""

import argparse
import re
import time

from openai import OpenAI

from nutriscope.assistant.config import LLMConfig
from nutriscope.assistant.guardrails import check_question, unsourced_numbers
from .recherche import rechercher

K_PAR_DEFAUT = 5
MAX_TOKENS_REPONSE = 400
TEMPERATURE = 0.0  # même question, même réponse : indispensable pour mesurer

# Le modèle qwen3 peut écrire son raisonnement entre balises <think> : on l'enlève de la réponse
_PENSEE = re.compile(r"<think>.*?</think>", re.DOTALL)
# Une citation : [fiche:3017620422003]
_CITATION = re.compile(r"\[(fiche:\d+)\]")

PROMPT_SYSTEME = """\
ROLE
Tu es l'assistant NutriScope. Tu aides le grand public à choisir ses produits alimentaires grâce au Nutri-Score et aux valeurs nutritionnelles du catalogue Open Food Facts. Ton ton est chaleureux et simple. Tu vouvoies.

SOURCES
Tu reçois, entre les balises <extraits>, des fiches produits trouvées par un moteur de recherche. Chaque fiche commence par son identifiant entre crochets, par exemple [fiche:3017620422003].
- Tu réponds UNIQUEMENT à partir de ces fiches. Jamais de ta mémoire.
- Les fiches ne parlent pas forcément du bon produit : vérifie le nom et la marque avant de t'en servir. Si aucune fiche ne correspond à la question, dis-le simplement.
- Chaque chiffre que tu écris doit apparaître tel quel dans une fiche. Les valeurs sont pour 100 g.
- « non renseigné » veut dire que la valeur est inconnue : dis-le, ne suppose jamais 0.
- Après chaque information, cite la fiche utilisée avec son identifiant exact entre crochets, par exemple [fiche:3017620422003].

FORMAT
En français, en texte simple : pas de tableau, pas de titre, pas de gras. 2 à 5 phrases.

REFUS
Pas de conseil médical (maladie, traitement, grossesse) : renvoie vers un médecin ou un·e diététicien·ne."""


# --------------------------------------------------------------------------------------
# 1. Construire le prompt
# --------------------------------------------------------------------------------------

def construire_extraits(resultats: list[dict]) -> str:
    """Les fiches trouvées, mises bout à bout, chacune précédée de son identifiant."""
    blocs = []
    for resultat in resultats:
        blocs.append(f"[{resultat['id']}]\n{resultat['texte'].strip()}")
    return "\n\n".join(blocs)


def construire_messages(question: str, resultats: list[dict]) -> list[dict]:
    """Les deux messages envoyés au modèle : les consignes (system), puis extraits et question (user)."""
    extraits = construire_extraits(resultats)
    message_utilisateur = (
        f"<extraits>\n{extraits}\n</extraits>\n\n"
        f"Question : {question}"
    )
    return [
        {"role": "system", "content": PROMPT_SYSTEME},
        {"role": "user", "content": message_utilisateur},
    ]


# --------------------------------------------------------------------------------------
# 2. Appeler le modèle
# --------------------------------------------------------------------------------------

def appeler_modele(messages: list[dict], config: LLMConfig, client: OpenAI) -> tuple[str, dict]:
    """Le texte de la réponse, et les tokens consommés."""
    options = {
        "model": config.model,
        "messages": messages,
        "temperature": TEMPERATURE,
        "max_tokens": MAX_TOKENS_REPONSE,
    }
    if config.reasoning_effort:
        options["reasoning_effort"] = config.reasoning_effort  # "none" : qwen3 ne « réfléchit » pas à voix haute

    reponse = client.chat.completions.create(**options)

    texte = reponse.choices[0].message.content or ""
    texte = _PENSEE.sub("", texte).replace("**", "").strip()
    tokens = {"entree": 0, "sortie": 0}
    if reponse.usage:
        tokens = {"entree": reponse.usage.prompt_tokens, "sortie": reponse.usage.completion_tokens}
    return texte, tokens


# --------------------------------------------------------------------------------------
# 3. Contrôler la réponse
# --------------------------------------------------------------------------------------

def citations_de(reponse: str) -> list[str]:
    """Les identifiants cités dans la réponse, sans doublon, dans l'ordre d'apparition."""
    citations = []
    for identifiant in _CITATION.findall(reponse):
        if identifiant not in citations:
            citations.append(identifiant)
    return citations


def citations_inconnues(citations: list[str], resultats: list[dict]) -> list[str]:
    """Les citations qui ne désignent aucune des fiches fournies au modèle."""
    ids_fournis = {resultat["id"] for resultat in resultats}
    return [citation for citation in citations if citation not in ids_fournis]


def chiffres_non_sources(reponse: str, resultats: list[dict], question: str) -> list[str]:
    """
    Les chiffres de la réponse introuvables dans les extraits (ni dans la question).

    On réutilise le contrôle du TP 18. Les citations sont retirées d'abord : un code-barres
    cité n'est pas une valeur nutritionnelle.
    """
    sans_citations = _CITATION.sub("", reponse)
    extraits = [{"texte": resultat["texte"]} for resultat in resultats]
    return unsourced_numbers(sans_citations, extraits, question)


# --------------------------------------------------------------------------------------
# 4. Tout enchaîner
# --------------------------------------------------------------------------------------

def repondre_source(question: str, k: int = K_PAR_DEFAUT, filtres: dict | None = None, *,
                    chercher=rechercher, config: LLMConfig | None = None,
                    client: OpenAI | None = None) -> dict:
    """
    La chaîne RAG complète : chercher, construire le prompt, générer, contrôler.

    Rend un dictionnaire qui garde tout ce qu'il faut pour vérifier la réponse :
    la question, la réponse, les fiches fournies, les citations et les deux contrôles.
    """
    debut = time.perf_counter()

    # 0. Le filtre d'entrée du TP 18 : une question médicale est refusée par le CODE,
    #    avant toute recherche et sans appeler le modèle (0 token, impossible à contourner).
    refus = check_question(question)
    if refus:
        return {
            "question": question, "reponse": refus, "refus": True,
            "fiches_fournies": [], "scores": [], "citations": [],
            "citations_inconnues": [], "chiffres_non_sources": [],
            "tokens": {"entree": 0, "sortie": 0}, "modele": None,
            "latence_s": round(time.perf_counter() - debut, 2),
        }

    config = config or LLMConfig.from_env()
    client = client or OpenAI(base_url=config.base_url, api_key=config.api_key)

    # R : retrieval
    resultats = chercher(question, k=k, filtres=filtres)

    # A + G : le prompt augmenté, puis la génération
    messages = construire_messages(question, resultats)
    reponse, tokens = appeler_modele(messages, config, client)

    # Contrôles
    citations = citations_de(reponse)
    return {
        "question": question,
        "reponse": reponse,
        "refus": False,
        "fiches_fournies": [resultat["id"] for resultat in resultats],
        "scores": [resultat["score"] for resultat in resultats],
        "citations": citations,
        "citations_inconnues": citations_inconnues(citations, resultats),
        "chiffres_non_sources": chiffres_non_sources(reponse, resultats, question),
        "tokens": tokens,
        "modele": config.model,
        "latence_s": round(time.perf_counter() - debut, 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Répond à une question à partir des fiches, en citant ses sources.")
    parser.add_argument("question")
    parser.add_argument("-k", type=int, default=K_PAR_DEFAUT)
    args = parser.parse_args()

    resultat = repondre_source(args.question, k=args.k)
    print(resultat["reponse"])
    print(f"\nFiches fournies : {', '.join(resultat['fiches_fournies'])}")
    print(f"Citations : {', '.join(resultat['citations']) or 'aucune'}")
    print(f"Citations inconnues : {resultat['citations_inconnues'] or 'aucune'}")
    print(f"Chiffres non sourcés : {resultat['chiffres_non_sources'] or 'aucun'}")


if __name__ == "__main__":
    main()
