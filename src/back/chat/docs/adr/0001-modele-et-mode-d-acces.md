# ADR 0001 — Prototyper l'assistant avec qwen3:8b en local (Ollama dans Docker, sur GPU)

Date : 09/11/2026 — Statut : acceptée (pour le prototype du TP 18 ; à réexaminer avant la mise en ligne, TP 23)

## Contexte

L'assistant NutriScope répond aux questions sur un produit à partir du catalogue de l'équipe,
via l'outil `chercher_produit`. Il faut un modèle qui sait appeler des outils, et décider
comment on y accède. Contraintes :

- **appel d'outils fiable** : le modèle doit écrire un JSON d'arguments valide et s'en tenir aux données reçues ;
- **confidentialité** : les questions des utilisateurs (« je suis diabétique… ») sont potentiellement des données de santé ;
- **pas de secret dans le dépôt** : une éventuelle clé vient de `.env`, ignoré par git ;
- **coût** : projet de formation, pas de budget d'API ;
- **latence** : une page de chat, l'utilisateur attend la réponse.

## Options

| Option | Exemple | Où partent les questions |
| --- | --- | --- |
| A. Modèle local | `qwen3:8b` dans Ollama (Docker), sur notre GPU | nulle part : la machine |
| B. API hébergée en Europe | fournisseur européen, API compatible OpenAI | serveurs du fournisseur, dans l'UE |
| C. API commerciale grand public | grands fournisseurs américains | serveurs du fournisseur, souvent hors UE |

Le code est le même pour les trois (bibliothèque `openai`, format « function calling ») :
passer de A à B ou C, c'est changer `LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_MODEL` et `LLM_API_KEY`
dans `.env` (`src/nutriscope/assistant/config.py`).

## Critères

Mesures faites par nous (`notebooks/tp18_demo.ipynb`, section 2, et essais du 09/11/2026), sur
un i7-11700, 32 Go de RAM et une NVIDIA Quadro RTX 4000 (8 Go), Ollama 0.40.14 :

| Mesure (option A) | Valeur |
| --- | --- |
| « Dis bonjour », conteneur **sans** accès au GPU, raisonnement activé | plus de 300 s (abandonné) |
| « Dis bonjour », sur GPU, raisonnement activé (374 tokens générés) | 8,1 s |
| « Dis bonjour », sur GPU, raisonnement coupé (`LLM_EFFORT=none`) | 0,1 s |
| Appel outillé (2 appels au modèle + 1 outil), premier appel après déchargement | 6,6 s |
| Appel outillé, modèle chargé : médiane de 5 répétitions | **3,1 s** (3,13 à 3,15) |
| Tokens par question outillée (entrée + sortie) | ~1 800 à 2 500 |
| Premier chargement après création du conteneur (lecture des 5 Go sur disque) | 56 s |

| Critère | A. Local (qwen3:8b) | B. API européenne | C. API commerciale |
| --- | --- | --- | --- |
| Coût | 0 € par appel (électricité, matériel déjà là) | tokens × prix : ~2 000 tokens/question × prix au million (à relever au jour du choix, `LLM_PRIX_*`) | idem B, prix à relever |
| Latence | 3,1 s mesurée (à chaud), 6,6 s à froid ; inutilisable sans GPU | non mesurée (pas de clé) ; dépend du réseau et du fournisseur | non mesurée (pas de clé) |
| Confidentialité | maximale : rien ne sort de la machine | données traitées dans l'UE (RGPD), contrat à lire | données hors UE possibles, conditions à vérifier |
| Qualité | correcte une fois le prompt durci ; trois écarts relevés en démo (voir conséquences) | modèles plus gros : meilleur suivi des consignes attendu, non mesuré | idem B |
| Mise en place | Docker + 5 Go + GPU NVIDIA recommandé | une clé dans `.env` | une clé dans `.env` |

## Décision

**Option A : `qwen3:8b` dans Ollama, sur le GPU, raisonnement coupé (`LLM_EFFORT=none`), température 0.**

- C'est le modèle imposé pour le TP, gratuit, et il appelle correctement l'outil une fois sa
  description précisée : 8 questions de démonstration, 0 chiffre non sourcé.
- Les questions ne quittent pas la machine : c'est le choix le plus prudent tant qu'on ne sait
  pas encadrer des questions qui touchent à la santé.
- 3,1 s par question outillée suffit pour un prototype. Couper le raisonnement est le levier
  principal : 0,1 s au lieu de 8,1 s pour une réponse courte, et une boucle d'outils qui ne
  dépend pas de longs textes de réflexion.
- Le passage à B ne demande aucun changement de code : on garde l'option ouverte.

## Conséquences

Positives
- Coût nul, aucune clé à protéger, aucune donnée envoyée à un tiers.
- Démonstration reproductible : température 0, même modèle pour toute l'équipe (`scripts/ollama/setup.sh`).

Négatives
- **Dépendance au GPU** : sans lui, une réponse prend plusieurs minutes. Le conteneur de la
  machine de démonstration avait été créé sans `--gpus=all` ; il a fallu le recréer (le
  script `02_ollama.sh` le signale désormais, sans le recréer lui-même).
- **Qualité limitée d'un modèle de 8 milliards de paramètres** : lors de la première exécution, il a mis des
  codes-barres dans `nom`, a lu une valeur `null` comme « ne contient pas », et a ignoré le statut
  `ambigu`. Tout a été corrigé par la description de l'outil et le prompt, mais chaque consigne
  ajoutée coûte des tokens, et la recommandation reste mal suivie. Les garde-fous qui comptent
  (refus médical, contrôle des chiffres, validation des arguments) sont donc dans le code, pas
  confiés au modèle.
- **Contexte de 4 096 tokens** par défaut côté Ollama : une question outillée en utilise déjà
  ~2 000. Une conversation avec historique, ou un RAG (TP 21), le dépasserait : il faudra
  augmenter `num_ctx` ou changer d'option.
- **Une seule machine sert le modèle** : pas de montée en charge. Pour une mise en ligne (TP 23),
  l'option B est à mesurer (latence, prix du jour) avant de trancher dans une nouvelle ADR.

*Données : © Open Food Facts contributors — licence ODbL.*
