# ADR 0006 — Les relances sont réécrites en question autonome avant l'agent

Date : 26/11/2026 — Statut : **acceptée** — Concerne la conversation du TP 21

## Contexte

Le TP 21 ajoute une mémoire courte : `Conversation` (`assistant/conversation.py`) garde les trois
derniers échanges et les redonne à l'agent. Elle garde la question et le **texte final** de
l'assistant, pas les messages d'outil (contexte de 4 096 tokens, RGPD).

Le scénario imposé `bon_pourquoi_mieux_bio` (`assistant/scenarios.json`) échouait sur 3 tours sur 4 :

| Tour | Outil attendu | Ce que faisait le modèle 4B |
|---|---|---|
| « Le Nutella est-il bon ? » | `chercher_produit` | refusait de juger le goût et proposait de chercher, sans le faire |
| « Pourquoi ? » | aucun (historique) | rappelait `chercher_produit`, parfois avec `nom: "Pourquoi ?"` |
| « Propose mieux » | `substituer` | appelait `substituer` avec un code inventé de mémoire (3017620422003), le code rendu par l'outil n'étant plus dans l'historique |
| « Et en bio ? » | `substituer` | recopiait l'alternative précédente en l'appelant « bio », sans appeler d'outil |

Trois premières corrections ont réglé les trois premiers tours :

- **Mémoire** : le message de l'assistant gardé en mémoire porte une note
  `[Produits vus : nom (code)]` (`remembered_text`), sans valeur nutritionnelle ;
- **Revue des chiffres** : l'historique compte comme fait (`agent.py`), puisque ses réponses ont passé
  la revue au tour où elles ont été écrites ;
- **Prompt** : « X est-il bon ? » est une demande de renseignement ; un simple « Pourquoi ? » se
  répond depuis l'historique ; `nom` n'est jamais un mot de la question ; une relance de label
  rappelle `substituer`.

Le tour 4 restait KO. Trois formulations de la consigne (prompt, description de `substituer`, note de
mémoire sur les labels demandés) n'ont rien changé sur cinq passages au total : le modèle invente
toujours l'alternative « bio ». C'est une fausse réponse, pas seulement un outil oublié.

## Options étudiées

| Option | Pour | Contre |
|---|---|---|
| Exemple multi-tours dans le prompt | aucun code | sans garantie, après trois consignes inefficaces ; ~60 tokens à chaque appel |
| Relecture des labels, comme celle des chiffres | rattrape toute mention de label inventée | dépend d'un tour de relecture que le modèle peut ignorer (repli, tour KO) |
| Garde-fou : l'agent appelle `substituer` lui-même si la question demande un label | déterministe | ne corrige que ce cas ; faux positif sur « le Nutella est-il bio ? » |
| **Réécrire la relance en question autonome** | règle toutes les relances (« pourquoi ? », « et en bio ? ») ; un nœud LangGraph, dans le thème du TP | un appel au modèle de plus par tour ; une réécriture ratée fausse le tour |

## Décision

Un nœud `reformuler` est ajouté avant `assistant` dans le graphe de `Conversation`
(`START → reformuler → assistant → END`), activé par `Conversation(..., rewrite=True)`.

- **Réécriture** (`assistant/rewrite.py`, consignes dans `assistant/rewrite_prompt.txt`) : un appel au
  modèle **sans outil**, qui reçoit l'historique en un seul texte (il le lit comme une donnée, il ne
  poursuit pas la conversation) et rend une phrase autonome, avec le nom et le code-barres du produit
  tirés de la note `[Produits vus]` :
  « Et en bio ? » → « Propose une alternative bio mieux notée au Nutella B-Ready (code 8000500264850). »
- **L'agent garde l'historique** en plus de la question réécrite : « Pourquoi ? » se répond toujours
  sans outil, comme l'exige le scénario.
- **La mémoire garde la question originale** : la question réécrite ne sert qu'au tour en cours (champ
  `standalone` de l'état, vidé à la fin du tour). Elle est affichée par `AssistantAnswer.show()`
  (`[reformulée]`), jamais journalisée.
- **Garde-fous en code** : la question originale est donnée à l'agent au premier tour (pas d'appel), pour
  une question médicale (la réécriture ne doit pas pouvoir effacer « je suis diabétique »), si le modèle
  échoue, rend une réponse vide ou de plus de 300 caractères, ou cite un code-barres absent de
  l'historique et de la question (l'erreur du tour 3 d'origine).
- **Mesures** : l'appel de réécriture compte dans les appels, tokens, coût et latence du tour.
- **Désactivée par défaut** : les tests du TP 21, écrits d'avance, rejouent des réponses dans l'ordre ;
  un appel de plus les décalerait. Les scénarios l'activent ; `--no-rewrite` la retire, pour comparer.

## Ce qu'on a mesuré (26/11/2026, qwen3-vl-4b-instruct, llama.cpp)

| Configuration | Passages | Tours KO |
|---|---|---|
| Départ | 1 | 3 sur 4 (tours 1, 3, 4) |
| Mémoire + revue + prompt | 5 | 1 sur 4 à chaque passage (tour 4, alternative « bio » inventée) |
| **+ réécriture des relances** | 4 | **0** ; réponses identiques d'un passage à l'autre |

Avec la réécriture, le tour 4 appelle `substituer({"code": "8000500264850", "labels": ["organic"]})`
et répond « aucune alternative bio mieux notée dans le catalogue », ce qui est exact. Coût : environ
500 tokens d'entrée et moins d'une seconde de plus par tour, à partir du deuxième.

## Conséquences

- ➕ Toutes les relances arrivent à l'agent sous une forme qu'il traite déjà bien (« Propose mieux »
  passait sans historique).
- ➕ L'agent n'est pas modifié : refus médical, scanner, revue des chiffres et replis restent les mêmes.
- ➖ Un appel au modèle de plus par tour ; le contexte de 4 096 tokens n'est pas en jeu (pas d'outils
  ni de prompt système de l'agent dans cet appel).
- ➖ Une réécriture fausse mais plausible (mauvais produit, label perdu) n'est pas détectée : seuls les
  codes inventés le sont. `[reformulée]` dans la trace permet de la relire.
- ➖ Un seul scénario mesuré, très stable : d'autres relances (« et en végane ? », « compare avec les
  Pringles ») restent à ajouter à `scenarios.json` pour mesurer plus largement.
- ➖ L'historique comptant comme fait, un chiffre recopié d'une réponse précédente passe la revue : sans
  la réécriture, c'est ce qui laissait passer l'alternative « bio » inventée.

Sources : brief TP 21 (scénario imposé) ; passages du 26/11/2026 (`python -m nutriscope.assistant.scenarios`).
