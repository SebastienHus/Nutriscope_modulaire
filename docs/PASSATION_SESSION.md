# Passation : reprise dans un nouvel onglet (mise à jour le 07/12/2026, fin d'après-midi)

À lire en premier. Ensuite : `README.md`, `docs/modules.md`, `docs/PLAN_REFACTO_MODULAIRE.md`.

## Règles de travail (demandées par l'utilisateur)

- **Solutions maison** avec les outils du cours (FastAPI, httpx, Pydantic, pytest, Docker, bibliothèque standard).
- **Tests pertinents seulement** : 2 ou 3 par route, chacun avec sa raison d'être.
- **Pas de boîte de dialogue de question** : les questions vont, brèvement, à la fin de la réponse.
- Code en anglais, documentation en français.
- **On s'adapte aux modules** : c'est le routeur qui compense.

## Fait le 07/12 (programme du jour, points 1 à 5)

- **Dépôt neuf** `cours/exo/Nutriscope_modulaire` (branche `main`, rien de poussé), remote `equipe`
  = le dossier local du dépôt d'équipe. Un commit d'import par module, avec la source citée.
- **Découpage** : 10 modules dans `src/back/`, chacun avec son `module.toml` (champ `origine`).
  Tableau généré : `docs/modules.md` (7 collectifs, 1 mixte : `rag`, 2 perso : `chat`, `scanner`).
- **Paquet `nutriscope` réparti** entre les modules (paquet d'espace de noms, sans `__init__.py`) :
  aucun import collectif modifié. Retouches limitées aux chemins vers la racine du dépôt.
- **Mon assistant** renommé `nutriscope.assistant` → paquet `chat` (module `chat`) : le nom était
  pris par l'assistant collectif. Les deux assistants restent accessibles (question 3 ci-dessous).
- **Routeur étendu** (`src/back/gateway`) : registre sur `src/back/*/module.toml`, types de module,
  `pythonpath`, fabrique, délai par module, `/health` et `/ready`, modules en échec isolés,
  Swagger avec l'origine par module, recensement qui garde les commentaires, `gateway.paths` (.pth).
- **Routes écrites** : `rag` (`GET /recherche`, `POST /reponse`, `/ready`), `scanner`
  (`POST /etiquettes`). `produits` et `chat` branchés tels quels.
- **Tests** : 550 passent, 4 ignorés (mot de passe PostgreSQL, photos non téléchargées).
- **Essai réel** du routeur sur les vrais modules : erreurs au format commun, `/ready` 503 tant que la
  base n'a pas de mot de passe (pas de `.env` dans le dépôt neuf), Ollama arrêté → 503 propre.
- **Contrat du front** : `docs/contrat-front.md` (point 6 : à donner au VS Code du Streamlit).

## Reste à faire

1. Copier `.env` (et `secrets/` si besoin) depuis le dépôt d'équipe, pour la base et le modèle.
2. Donner `docs/contrat-front.md` à la session Streamlit (chemin du projet à demander).
3. Routes pour `image` (photo → rayon) et `score` (prédire un Nutri-Score manquant) : bibliothèques pour l'instant.
4. Docker (TP 25, le 15/12) : un conteneur par service + le routeur en mode `network`. Les
   `depends_on` des manifestes disent quels dossiers copier dans chaque image.
5. ADR « API et routeur maison », notebooks pas à pas (plan, étapes 7 et 8).
6. Les notebooks collectifs ajoutent encore `ROOT/src` au chemin : inutile mais sans effet
   grâce au `.pth` ; à nettoyer quand on les touche.

## Questions ouvertes

1. Nom et emplacement du dépôt neuf (`Nutriscope_modulaire` par défaut ; renommable tant que rien n'est poussé).
2. Chemin du projet Streamlit.
3. L'assistant à mettre en avant dans le front : celui de l'équipe (`/api/produits/api/v1/assistant`) ou `chat`.

## Mise à jour (07/12, soir)

- Décisions de l'utilisateur : `chat` est l'assistant du front, celui de l'équipe sera décommissionné ;
  toutes les fonctionnalités ont une route, et une route qui ne débouche sur rien mène à un écran
  « pas encore implémenté », « partiellement implémenté » ou d'erreur.
- Routeur : `[module.planned]` (501 `not_implemented`), `[module.partial]` (`X-Implementation: partial`),
  `profil = "demo"` (`GATEWAY_PROFILS`).
- Module `labo` fait (FICHE_MODULE_LABO, étapes 3, 4 et 6) : 6 chapitres, 4 tests.
- `chat` ne dépend plus du collectif. `.env` copié (il n'y a pas de `secrets/` dans le dépôt d'équipe).
- Session Streamlit : `nutriscope-team-delegue-95`, contrat transmis (`docs/contrat-front.md`).
  Emplacement proposé : `src/front/` du dépôt modulaire, à confirmer par l'utilisateur.
- Tests : 558 passent, 4 ignorés.
