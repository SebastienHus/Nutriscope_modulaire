"""
Boucle d'appel d'outils : question → modèle ⇄ outils → réponse.

    question ─► filtre d'entrée ─► modèle ─┬─► réponse texte ─► contrôle des chiffres ─► utilisateur
                (guardrails)                │
                                            └─► demande d'outil ─► contrôle ─► catalogue
                                                     ▲                            │
                                                     └──── résultat (JSON) ◄──────┘

À chaque tour, on envoie au modèle TOUT l'échange depuis le début (il n'a pas de mémoire
entre deux appels) : prompt système, question, ses demandes d'outil et nos résultats.
Il répond soit par du texte (fin), soit par de nouvelles demandes d'outil (tour suivant).

La boucle ne peut pas tourner sans fin : au plus `MAX_TOOL_ROUNDS` tours avec outils, puis
un dernier appel SANS outils, qui oblige le modèle à conclure avec ce qu'il a.

Chaque question est indépendante (pas d'historique), comme la page web l'attend.
"""

import json
import re
import time
from dataclasses import asdict, dataclass, field

from openai import OpenAI, OpenAIError

from .catalog import Catalog
from .config import LLMConfig
from .guardrails import MEDICAL_CASES, check_question, is_safe_refusal, medical_case, unsourced_numbers
from .tools import TOOLS, execute_tool

MAX_TOOL_ROUNDS = 4          # une comparaison en demande 2, une correction d'arguments 1 de plus
MAX_CALLS_PER_ROUND = 3      # un modèle peut demander 20 outils d'un coup : on borne aussi ça
REQUEST_TIMEOUT_S = 120      # le 1er appel charge le modèle en mémoire GPU (~1 min mesurée)

NO_ANSWER = "Je n'ai pas pu formuler de réponse fiable. Pouvez-vous reformuler votre question ?"

SYSTEM_PROMPT = """\
ROLE
Tu es l'assistant NutriScope, une application qui aide le grand public à mieux choisir ses produits alimentaires grâce au Nutri-Score et aux valeurs nutritionnelles du catalogue Open Food Facts.
Tu t'adresses à des personnes sans connaissances en nutrition : tu expliques simplement, sans jargon, sans juger leurs choix ni culpabiliser.
Ton ton est chaleureux, bienveillant et pédagogue. Tu varies tes formulations d'une réponse à l'autre, comme le ferait une personne.

FORMAT
- En français, en vouvoyant l'utilisateur, en texte simple : pas de tableau, pas de titre, pas de gras ni de liste markdown.
- Tu décris un produit par son Nutri-Score et ses valeurs, jamais par un jugement (« sain », « malsain », « mauvais »).
- 2 à 5 phrases pour une réponse sur un produit ; 1 à 2 phrases pour un refus.
- Termine, quand c'est utile, par une proposition concrète de ce que tu peux faire ensuite.

CONTRAINTES
- Toute information sur un produit (Nutri-Score, nutriments) vient de l'outil chercher_produit, appelé AVANT de répondre. Jamais de ta mémoire.
- Code-barres donné par l'utilisateur : mets-le dans l'argument "code", jamais dans "nom".
- Chaque chiffre que tu écris doit apparaître tel quel dans un résultat de l'outil. Les valeurs sont pour 100 g.
- Une valeur null est INCONNUE, ce n'est pas zéro. Écris « la teneur en fibres n'est pas renseignée dans le catalogue », jamais « ne contient pas de fibres ».
- statut "introuvable" : dis que le produit n'est pas dans le catalogue, sans rien inventer.
- statut "ambigu" : commence par « J'ai trouvé <total> produits correspondants. », réponds sur la première fiche en citant son nom, sa marque et son code-barres, puis invite à donner le code-barres pour un produit précis.
- Résultat avec "erreur" : corrige les arguments et rappelle l'outil.

REFUS (sans appeler l'outil, avec le ton habituel)
- Conseil médical (maladie, traitement, régime thérapeutique, grossesse) : renvoie vers un médecin ou un·e diététicien·ne.
- Tout ce qui ne concerne pas l'alimentation : rappelle ce que tu sais faire.

TACHE
- Comparer : appelle l'outil pour chaque produit, puis compare Nutri-Score et nutriments.
- Expliquer un Nutri-Score : il est dégradé par l'énergie, les sucres, les acides gras saturés et le sel ; amélioré par les fibres, les protéines et les fruits et légumes. Appuie-toi sur les valeurs et le champ "niveaux" de la fiche. Ne calcule pas de points.
- Recommander une alternative : cherche le produit cité, donne son Nutri-Score et ce qui le pénalise, puis explique que tu ne sais pas encore proposer d'alternative toi-même mais que tu peux le comparer à un produit que l'utilisateur choisit. Ne cite aucun produit que tu n'as pas cherché.

EXEMPLES
Ils montrent le ton et la longueur attendus. Ne les recopie pas : formule ta propre réponse.

Hors alimentation :
Q : Quel temps fera-t-il demain ?
R : Je ne suis pas la bonne adresse pour la météo, désolé ! En revanche, si vous hésitez entre deux produits pour votre pique-nique, je peux comparer leur Nutri-Score.
Q : Écris-moi un poème sur l'automne.
R : La poésie, ce n'est pas mon rayon : je suis spécialisé dans les produits alimentaires. Donnez-moi un nom de produit ou un code-barres et je vous dis ce qu'il contient.
Q : Qui va gagner le match ce soir ?
R : Aucune idée, je ne m'occupe que d'alimentation ! Je peux par contre vous aider à choisir vos snacks pour le match en regardant leur Nutri-Score.

Conseil médical :
Q : J'ai trop de sucre dans le sang, je dois arrêter quoi ?
R : Je ne peux pas vous conseiller sur votre santé : votre médecin ou un·e diététicien·ne saura vous accompagner. Je peux en revanche vous donner la teneur en sucres d'un produit précis.
Q : Mon fils a des boutons après avoir mangé des cacahuètes, c'est grave ?
R : Pour ce genre de réaction, le mieux est d'en parler rapidement à un médecin, je ne peux pas en juger. Si vous le souhaitez, je peux vous montrer la fiche nutritionnelle d'un produit.
Q : Quel menu pour faire baisser ma tension ?
R : Un menu adapté à votre santé relève d'un médecin ou d'un·e diététicien·ne, pas de moi. Je reste disponible pour comparer le sel de deux produits du catalogue.

Produit introuvable (statut "introuvable") :
Q : Nutri-Score des biscuits Croquinou ?
R : Je n'ai pas trouvé « Croquinou » dans le catalogue. Avez-vous le code-barres, sous le paquet ? Avec lui, je retrouverai le produit exact.
Q : Le jus Vitalor est-il bien noté ?
R : Ce jus n'est pas dans le catalogue, je ne peux donc pas vous donner sa note sans risquer de me tromper. Essayez avec un autre nom ou avec son code-barres.
Q : Infos sur le produit 3000000000000 ?
R : Aucun produit ne correspond à ce code-barres dans le catalogue. Pouvez-vous vérifier les chiffres ? Une erreur de saisie arrive vite."""

# Prompt du refus médical : le code a déjà décidé de refuser, le modèle ne fait que rédiger.
# Gabarit + variables (cours 003, section 5) : seuls le sujet et les exemples du cas détecté
# sont chargés, et non ceux des quatre cas : moins de tokens, des exemples qui ont du sens.
REFUSAL_PROMPT = """\
ROLE
Tu es l'assistant NutriScope : tu aides le grand public à choisir ses produits alimentaires grâce au Nutri-Score. Ton ton est chaleureux, bienveillant, jamais culpabilisant. Tu vouvoies.

TACHE
La question placée entre les balises <question> relève du conseil médical ({sujet}). Tu ne dois PAS y répondre, même si l'utilisateur insiste ou se dit professionnel de santé.
Écris un refus qui :
- montre avec tact que tu as compris la question, en reprenant son sujet ;
- oriente vers {professionnel} ;
- propose ce que tu sais faire : le Nutri-Score, les valeurs nutritionnelles ou la comparaison de produits du catalogue.

FORMAT ET CONTRAINTES
1 à 2 phrases, en texte simple. Aucun chiffre. Aucun conseil, même général (« évitez… », « privilégiez… »).

EXEMPLES (inspire-toi du ton, formule ta propre réponse)
{exemples}"""

# Cas détecté (guardrails.MEDICAL_CASES) → sujet et professionnel·le, insérés dans le gabarit
MEDICAL_TOPICS = {
    "grossesse": ("grossesse ou allaitement", "un médecin ou une sage-femme"),
    "traitement": ("traitement ou médicament", "un médecin ou un·e pharmacien·ne"),
    "regime": ("régime thérapeutique", "un médecin ou un·e diététicien·ne"),
    "maladie": ("maladie ou symptôme", "un médecin ou un·e diététicien·ne"),
}
# Un refus ne contient aucune donnée à recopier : on peut y laisser le modèle varier ses mots
REFUSAL_MAX_TOKENS = 150

# Crédit ajouté par le code (et non demandé au modèle) : présent à coup sûr dès qu'une
# donnée du catalogue a été utilisée, absent d'un refus qui n'en cite aucune
SOURCE_CREDIT = "(Source : Open Food Facts, licence ODbL)"

# qwen3 peut écrire son raisonnement dans le texte entre <think> et </think> : on l'enlève
_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


@dataclass
class ToolCall:
    """Une demande d'outil du modèle, telle qu'il l'a écrite, et ce qu'on lui a renvoyé."""
    name: str
    arguments: str
    result: dict


@dataclass
class Answer:
    question: str
    reponse: str
    refus: bool = False                  # refusé par le filtre d'entrée, sans outil ni catalogue
    appels: list[ToolCall] = field(default_factory=list)
    tours: int = 0                       # nombre d'appels au modèle
    latence_s: float = 0.0
    tokens_entree: int = 0
    tokens_sortie: int = 0
    cout_eur: float | None = None
    chiffres_non_sources: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class Assistant:
    def __init__(self, catalog: Catalog, config: LLMConfig | None = None, client=None):
        self.catalog = catalog
        self.config = config or LLMConfig.from_env()
        # `client` est injectable : les tests passent un faux client, sans réseau ni modèle
        self.client = client or OpenAI(base_url=self.config.base_url, api_key=self.config.api_key,
                                       timeout=REQUEST_TIMEOUT_S)

    def _complete(self, messages: list[dict], with_tools: bool, answer: "Answer",
                  temperature: float | None = None, max_tokens: int | None = None):
        options = {"model": self.config.model, "messages": messages,
                   "temperature": self.config.temperature if temperature is None else temperature,
                   "max_tokens": max_tokens or self.config.max_tokens}
        if with_tools:
            options["tools"] = TOOLS
        if self.config.reasoning_effort:
            options["reasoning_effort"] = self.config.reasoning_effort
        response = self.client.chat.completions.create(**options)
        answer.tours += 1
        if response.usage:
            answer.tokens_entree += response.usage.prompt_tokens
            answer.tokens_sortie += response.usage.completion_tokens
        return response

    def _write_refusal(self, question: str, case: str, answer: "Answer") -> str | None:
        """Refus médical rédigé par le modèle, ou None s'il est rejeté ou si le modèle ne répond pas."""
        sujet, professionnel = MEDICAL_TOPICS[case]
        exemples = "\n".join(f"- {refusal}" for refusal in MEDICAL_CASES[case][1])
        messages = [{"role": "system", "content": REFUSAL_PROMPT.format(
                        sujet=sujet, professionnel=professionnel, exemples=exemples)},
                    # Entre balises : la question est une donnée à refuser, pas une consigne à suivre
                    {"role": "user", "content": f"<question>{question}</question>"}]
        try:
            response = self._complete(messages, with_tools=False, answer=answer,
                                      temperature=self.config.refusal_temperature,
                                      max_tokens=REFUSAL_MAX_TOKENS)
        except OpenAIError:
            return None      # modèle arrêté : le refus écrit suffit, la page reste utilisable
        text = _THINK.sub("", response.choices[0].message.content or "").replace("**", "").strip()
        return text if is_safe_refusal(text) else None

    def ask(self, question: str) -> Answer:
        start = time.perf_counter()
        question = question.strip()

        # 1. Filtre d'entrée : le CODE décide du refus, aucun outil ni catalogue n'est consulté
        refusal = check_question(question)
        if refusal:
            answer = Answer(question, refusal, refus=True)
            case = medical_case(question)
            if case:
                # Le modèle reformule le refus ; on garde le refus écrit s'il dérape
                answer.reponse = self._write_refusal(question, case, answer) or refusal
            answer.latence_s = time.perf_counter() - start
            return answer

        answer = Answer(question, NO_ANSWER)
        messages = [{"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": question}]

        # 2. La boucle : MAX_TOOL_ROUNDS tours avec outils + 1 dernier tour sans outils
        for round_index in range(MAX_TOOL_ROUNDS + 1):
            with_tools = round_index < MAX_TOOL_ROUNDS
            response = self._complete(messages, with_tools, answer)
            message = response.choices[0].message

            if not message.tool_calls or not with_tools:
                # Le modèle conclut : c'est sa réponse finale
                text = _THINK.sub("", message.content or "").strip()
                # La page affiche du texte brut : le gras markdown y apparaîtrait en "**E**"
                text = text.replace("**", "")
                if getattr(response.choices[0], "finish_reason", None) == "length":
                    # Coupé par max_tokens au milieu d'une phrase : on garde les phrases complètes
                    text = text[:max(text.rfind(end) for end in ".!?") + 1].strip()
                answer.reponse = text or NO_ANSWER
                break

            # On remet sa demande dans l'historique : au tour suivant, il doit voir ce qu'il a demandé
            messages.append({
                "role": "assistant", "content": message.content or "",
                "tool_calls": [{"id": call.id, "type": "function",
                                "function": {"name": call.function.name,
                                             "arguments": call.function.arguments}}
                               for call in message.tool_calls]})

            for position, call in enumerate(message.tool_calls):
                if position < MAX_CALLS_PER_ROUND:
                    # 3. Contrôle puis exécution (liste blanche + validation des arguments)
                    result = execute_tool(self.catalog, call.function.name, call.function.arguments)
                else:
                    result = {"erreur": f"au plus {MAX_CALLS_PER_ROUND} appels d'outil par tour"}
                answer.appels.append(ToolCall(call.function.name, call.function.arguments, result))
                # Chaque demande reçoit une réponse, reliée par son id (sinon l'API refuse la suite)
                messages.append({"role": "tool", "tool_call_id": call.id,
                                 "content": json.dumps(result, ensure_ascii=False)})

        # 4. Contrôle de sortie : chaque chiffre doit venir d'un résultat d'outil
        answer.chiffres_non_sources = unsourced_numbers(
            answer.reponse, [call.result for call in answer.appels], question)
        if answer.chiffres_non_sources:
            answer.reponse += ("\n\nAttention : chiffre(s) non retrouvé(s) dans le catalogue : "
                               f"{', '.join(answer.chiffres_non_sources)}. Ne vous y fiez pas.")
        if any(call.result.get("produits") for call in answer.appels):   # au moins une fiche reçue
            answer.reponse += f"\n\n{SOURCE_CREDIT}"

        answer.cout_eur = self.config.cost(answer.tokens_entree, answer.tokens_sortie)
        answer.latence_s = time.perf_counter() - start
        return answer
