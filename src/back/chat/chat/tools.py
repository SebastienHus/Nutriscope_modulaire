"""
Outils que le modèle peut demander, et contrôle de ses demandes avant exécution.

Rappel du principe (cours 002, section 3) : le modèle n'exécute rien. Il écrit un nom
d'outil et des arguments JSON ; c'est notre code qui décide s'il les exécute. Tout ce qu'il
écrit est donc une donnée NON FIABLE, traitée comme une saisie utilisateur :
- le nom d'outil doit figurer dans `TOOL_FUNCTIONS` (liste blanche, pas d'`eval`, pas de getattr) ;
- les arguments sont relus un par un (`parse_arguments`) : type, bornes, clés inconnues ;
- une demande invalide ne lève pas d'exception : le modèle reçoit `{"erreur": ...}` et peut
  corriger sa demande au tour suivant.

`chercher_produit` est le contrat commun à toutes les équipes (TP 18, puis TP 21 et TP 23) :
son nom, ses arguments et la forme de son résultat ne doivent pas changer.
"""

import json

from .catalog import Catalog

SEARCH_TOOL_NAME = "chercher_produit"
DEFAULT_LIMIT = 3
MAX_LIMIT = 5
ALLOWED_ARGUMENTS = ("nom", "code", "limite")

# Déclaration envoyée au modèle avec chaque requête (format « function calling » d'OpenAI,
# compris tel quel par Ollama). La description est ce que le modèle lit pour décider de
# l'appeler : elle fait partie du prompt, elle se soigne comme lui.
SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": SEARCH_TOOL_NAME,
        "description": (
            "Cherche un produit alimentaire dans le catalogue NutriScope (Open Food Facts) et "
            "renvoie sa fiche : Nutri-Score et nutriments pour 100 g. Seule source autorisée "
            "pour toute valeur nutritionnelle. Donner `nom` ou `code`."),
        "parameters": {
            "type": "object",
            "properties": {
                "nom": {"type": "string",
                        "description": "Nom ou partie du nom du produit (casse et accents ignorés), "
                                       "sans code-barres."},
                # Mesuré dans la démo : sans cette phrase, qwen3 écrivait parfois
                # {"nom": "Coca-Cola 5449000000996"} et ne trouvait rien
                "code": {"type": "string",
                         "description": "Code-barres exact, en texte (8 à 13 chiffres). Dès que "
                                        "l'utilisateur donne un code-barres, le mettre ici, seul. "
                                        "Prioritaire sur `nom`."},
                "limite": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT,
                           "description": f"Nombre maximal de fiches (défaut {DEFAULT_LIMIT})."},
            },
            "additionalProperties": False,
        },
    },
}
TOOLS = [SEARCH_TOOL]


class ToolArgumentError(ValueError):
    """Demande d'outil invalide ; le message est renvoyé au modèle pour qu'il se corrige."""


def parse_arguments(raw) -> dict:
    """
    Arguments écrits par le modèle (texte JSON, ou dict déjà décodé) → arguments vérifiés.

    Lève `ToolArgumentError` avec une explication lisible par le modèle.
    """
    if isinstance(raw, str):
        try:
            # Un texte vide arrive parfois quand le modèle n'a mis aucun argument
            raw = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError as error:
            raise ToolArgumentError(f"arguments illisibles, JSON attendu ({error.msg})") from None
    if not isinstance(raw, dict):
        raise ToolArgumentError("les arguments doivent être un objet JSON, par exemple {\"nom\": \"nutella\"}")

    unknown = sorted(set(raw) - set(ALLOWED_ARGUMENTS))
    if unknown:
        raise ToolArgumentError(f"argument(s) inconnu(s) : {', '.join(unknown)} ; "
                                f"seuls {', '.join(ALLOWED_ARGUMENTS)} sont acceptés")

    name, code, limit = raw.get("nom"), raw.get("code"), raw.get("limite", DEFAULT_LIMIT)
    if name is not None and not isinstance(name, str):
        raise ToolArgumentError("`nom` doit être un texte")
    if code is not None and not isinstance(code, str):
        # Un code-barres en nombre perdrait ses zéros de tête (0012970425035 → 12970425035)
        raise ToolArgumentError("`code` doit être un texte, entre guillemets")
    name = name.strip() if name else None
    code = code.strip() if code else None
    if code is not None and not code.isdigit():
        raise ToolArgumentError("`code` ne doit contenir que des chiffres")
    # bool est un sous-type de int en Python (True == 1) : on l'exclut explicitement
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_LIMIT:
        raise ToolArgumentError(f"`limite` doit être un entier de 1 à {MAX_LIMIT}")
    if not name and not code:
        raise ToolArgumentError("donner au moins `nom` ou `code`")
    return {"nom": name, "code": code, "limite": limit}


def search_product(catalog: Catalog, raw_arguments) -> dict:
    """Outil `chercher_produit` : ne lève jamais d'exception pour une demande mal formée."""
    try:
        args = parse_arguments(raw_arguments)
    except ToolArgumentError as error:
        return {"erreur": str(error)}

    # Si les deux sont donnés, le code prime : on n'envoie pas le nom au catalogue
    total, cards = catalog.search(name=None if args["code"] else args["nom"],
                                  code=args["code"], limit=args["limite"])
    status = "introuvable" if total == 0 else "ok" if total == 1 else "ambigu"
    return {"statut": status, "total": total, "produits": cards}


# Liste blanche : nom d'outil → fonction. Le modèle ne peut déclencher QUE ce qui est ici.
# Au TP 21, le moteur de substitution viendra s'ajouter à cette table.
TOOL_FUNCTIONS = {SEARCH_TOOL_NAME: search_product}


def execute_tool(catalog: Catalog, name: str, raw_arguments) -> dict:
    """Exécute un outil demandé par le modèle, après contrôle de son nom."""
    function = TOOL_FUNCTIONS.get(name)
    if function is None:
        return {"erreur": f"outil inconnu : {name!r} ; outils disponibles : {', '.join(TOOL_FUNCTIONS)}"}
    return function(catalog, raw_arguments)
