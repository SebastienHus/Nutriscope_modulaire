"""
Réglages du modèle de langage, lus dans l'environnement (fichier `.env` à la racine).

Rien n'est écrit en dur dans le code : on change de modèle ou de fournisseur en
modifiant `.env`, sans toucher au Python. Le fichier `.env` est ignoré par git, la clé
d'API ne peut donc pas finir dans le dépôt (voir `.env.example` pour les noms).

Deux modes, choisis par `LLM_PROVIDER` :
- `ollama` (défaut) : modèle local dans Docker, API compatible OpenAI sur le port 11434 ;
- `api` : n'importe quelle API compatible OpenAI (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`).

Dans les deux cas le code client est le même (bibliothèque `openai`) : seule l'URL change.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# La racine du dépôt (pour le .env) : src/back/chat/chat/config.py → 4 dossiers plus haut.
# Calculée ici plutôt que lue dans nutriscope.options : chat ne dépend d'aucun module collectif.
ROOT_PATH = Path(__file__).resolve().parents[4]

OLLAMA_BASE_URL = "http://localhost:11434/v1"
OLLAMA_DEFAULT_MODEL = "qwen3:8b"


def _price(name: str) -> float | None:
    """Prix en euros par million de tokens, ou None si la variable est vide."""
    value = os.environ.get(name, "").strip()
    return float(value.replace(",", ".")) if value else None


@dataclass(frozen=True)
class LLMConfig:
    base_url: str
    model: str
    # repr=False : la clé n'apparaît jamais quand on affiche la config (print, logs, notebook)
    api_key: str = field(repr=False)
    # "none" coupe le raisonnement de qwen3 (<think>) : 0,1 s au lieu de 8 s par appel
    reasoning_effort: str | None = None
    # 0 : même question, même réponse ; indispensable pour une démo reproductible
    temperature: float = 0.0
    # Température des refus médicaux rédigés par le modèle : aucun chiffre à recopier,
    # on peut donc le laisser varier ses formulations sans risque pour les données
    refusal_temperature: float = 0.7
    # Plafond de tokens générés par appel : borne la longueur (et le coût) d'une réponse
    max_tokens: int = 400
    input_price: float | None = None     # € / million de tokens envoyés
    output_price: float | None = None    # € / million de tokens générés

    @classmethod
    def from_env(cls) -> "LLMConfig":
        # override=False : une variable déjà définie dans le terminal garde la priorité sur .env
        load_dotenv(ROOT_PATH / ".env", override=False)
        provider = os.environ.get("LLM_PROVIDER", "ollama").strip().lower()
        # Réglages de génération communs aux deux modes ; une variable vide garde la valeur par défaut
        generation = {
            "reasoning_effort": os.environ.get("LLM_EFFORT", "").strip() or None,
            "temperature": float(os.environ.get("LLM_TEMPERATURE", "").strip().replace(",", ".") or 0.0),
            "refusal_temperature": float(
                os.environ.get("LLM_TEMPERATURE_REFUS", "").strip().replace(",", ".") or 0.7),
            "max_tokens": int(os.environ.get("LLM_MAX_TOKENS", "").strip() or 400),
            "input_price": _price("LLM_PRIX_ENTREE"), "output_price": _price("LLM_PRIX_SORTIE")}

        if provider == "ollama":
            return cls(
                base_url=os.environ.get("LLM_BASE_URL") or OLLAMA_BASE_URL,
                model=os.environ.get("OLLAMA_MODEL") or os.environ.get("LLM_MODEL") or OLLAMA_DEFAULT_MODEL,
                api_key=os.environ.get("LLM_API_KEY") or "ollama",   # Ollama l'exige mais ne la vérifie pas
                **generation)

        # API distante : les trois variables sont obligatoires, on échoue tôt avec un message clair
        missing = [name for name in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL") if not os.environ.get(name)]
        if missing:
            raise RuntimeError(f"LLM_PROVIDER={provider} : variables manquantes dans .env : {', '.join(missing)}")
        return cls(base_url=os.environ["LLM_BASE_URL"], model=os.environ["LLM_MODEL"],
                   api_key=os.environ["LLM_API_KEY"], **generation)

    def cost(self, input_tokens: int, output_tokens: int) -> float | None:
        """Coût d'un échange en euros, si les prix sont renseignés (modèle local : 0 €)."""
        if self.input_price is None or self.output_price is None:
            return None
        return (input_tokens * self.input_price + output_tokens * self.output_price) / 1_000_000
