# Passation : reprise dans un nouvel onglet (07/12/2026)

À lire en premier par la session qui reprend. Ensuite :
- `PLAN_REFACTO_MODULAIRE.md` : la feuille de route, avec le programme du jour en tête ;
- `REFLEXION_ARCHITECTURE_NUTRISCOPE.md` : le pourquoi, et le pense-bête des questions 1 à 16.

## Règles de travail (demandées par l'utilisateur)

- **Solutions maison** avec les outils du cours (FastAPI, httpx, Pydantic, pytest, Docker, bibliothèque standard). Pas de Traefik, Kong ou Connexion : tout doit pouvoir être défendu en certification.
- **Tests pertinents seulement** : 2 ou 3 par route quand ils existent vraiment, jamais de remplissage. Dire pourquoi chaque test est là.
- **Pas de boîte de dialogue de question** (AskUserQuestion) : les questions vont, brèvement, à la fin de la réponse.
- Code en anglais, documentation en français (règle du cahier).
- **On s'adapte aux modules**, on ne leur impose aucune convention : c'est le routeur qui compense.

## Où sont les choses

| Quoi | Où |
|---|---|
| Dépôt d'équipe | `C:\Users\Administrateur\Desktop\cours\exo\Nutriscope_team_delegue` (branche courante `feature/tp19-rag`). Les 3 fichiers `.md` de la racine ne sont pas suivis par git. |
| Preuve de concept du routeur (concluante, 18 tests) | `C:\Users\Administrateur\Desktop\cours\28. API REST\poc_routeur_maison\` : `README.md`, `DEMO_ORAL.md`, `presenter.bat` |
| Code du routeur à reprendre | `poc_routeur_maison/src/gateway/` : `registry.py` (manifestes), `client.py` (local/réseau, lifespan), `errors.py` (format commun), `main.py` (relais, santé, Swagger), `openapi.py` (Swagger rassemblé), `scan.py` (recensement) |
| Cahier des TP | `brief/Cahier_TP_NutriScope.pdf`. TP 24 (Streamlit) le 09/12, TP 25 (Docker) le 15/12, TP 29 (monitoring : `/health`, `/ready`). |
| Front Streamlit | dans un autre VS Code de l'utilisateur, chemin à demander |

**État git :**
- `develop` contient les TP 21 à 23 collectifs : `src/nutriscope_api`, `web/` (nginx), `compose.yml` et `monitoring/`.
- Les branches de l'utilisateur ne sont **ni fusionnées ni poussées** :
  - `feature/tp18-scanner` (`scanner/`) ;
  - `feature/tp19-rag` (`rag/`, et l'assistant `POST /api/chat`) ;
  - `feature/tp18-llm-prompt-engineering`.

**Décision :** un **dépôt neuf**, rempli module par module. Pour chaque module : `git remote add equipe ../Nutriscope_team_delegue`, puis `git checkout equipe/<branche> -- <dossier>`, et un commit d'import qui cite la branche et le commit d'origine. Le nom et l'emplacement du dépôt sont à confirmer ; par défaut, à côté du dépôt d'équipe.

## Programme du jour (demandé)

1. Découper **tout** en modules `src/back/<module>/`, d'après le cahier (tableau ci-dessous).
2. Rendre l'**origine** visible d'un coup d'œil : les modules `collectif` sont ceux que l'utilisateur devra refaire lui-même à terme.
3. Mettre le système de routes partout et étendre le routeur à toute l'application.
4. Mettre à jour le Swagger rassemblé.
5. Passer la main pour le Streamlit, avec le contrat de la section 5 du plan.

## Découpage en modules, d'après le cahier

| Module | TP | Code existant (dans `develop`, sauf mention) | Origine | Type |
|---|---|---|---|---|
| `gateway` | 23 | `poc_routeur_maison/src/gateway` | perso | service (point d'entrée) |
| `produits` | 4, 23 | `src/nutriscope_api` (ORM, Alembic, routes `/products…`), `src/nutriscope/db`, `catalog.py`, `hybrid.py` | collectif | service |
| `score` (prédiction du Nutri-Score) | 14, 15 | `classification.py` (+ `tests/test_classification.py`) | collectif | service |
| `substitution` | 16 | `clustering.py`, `substitution.py` | collectif | service |
| `image` (classifieur photo) | 17 | `src/nutriscope/image/`, `models/image_classifier/`, `src/images_bucket/` | collectif | service |
| `scanner` (étiquette, vision) | 18 | **`feature/tp18-scanner` : `scanner/`** (`develop` en a une version collective, `src/nutriscope/scanner`) | perso | service, routes à écrire |
| `rag` | 19, 20 | **`feature/tp19-rag` : `rag/`** (`develop` : `src/nutriscope/rag`, `corpus/`, `evaluation/`) | perso | service, routes à écrire |
| `assistant` | 18, 21, 22 | `src/nutriscope/assistant/`, `tools/`, `llm_call.py` ; perso : `api.py` de tp19 (`POST /api/chat`) et le travail de tp18-llm-prompt | mixte | service |
| `donnees` (chargement, nettoyage, base, Parquet, pipeline) | 1, 2, 4, 9, 12, 13 | `reader.py`, `cleaning.py`, `create_database.py`, `load_lot.py`, `storage/`, `schema.py`, `pipeline.py`, `options.py` | collectif | **job**, sans routes |
| `analyse` (EDA, datastorytelling) | 10, 11 | `eda.py`, `figures.py`, `report.py`, notebooks | collectif | bibliothèque et notebooks, sans routes |
| `front` | 24 | Streamlit (autre VS Code) ; `web/` collectif laissé de côté | perso | front, n'appelle que le routeur |
| `monitoring` | 29 | `monitoring/` (Grafana, Loki, Prometheus) | collectif | infra, hors `src/back` |

**Voir l'origine d'un coup d'œil** (proposition à mettre en place) :
- un champ `origine = "collectif" | "perso" | "mixte"` dans chaque `module.toml` ;
- le recensement (`scan.py`) génère `docs/modules.md`, un tableau « module · origine · à refaire » trié par origine ;
- `/api/modules` renvoie aussi l'origine, ce qui la rend visible depuis le front.

**Swagger : dans le routeur, pas dans un module à part.** Le Swagger doit interroger le routeur pour décrire ses routes et ses erreurs. Un module séparé ajouterait un saut de plus sans rien gagner. Le Swagger reste donc dans `gateway/openapi.py`.

**Améliorations prévues du routeur :**
- `/ready` à côté de `/health` (TP 29) ;
- un entrypoint par fabrique (`factory = true`) ;
- le registre qui lit `src/back/*/module.toml` ;
- un dossier de module qui peut ne contenir que son `module.toml` (migration progressive) ;
- le champ `origine`.

## Questions encore ouvertes pour l'utilisateur

1. Le nom et l'emplacement du dépôt neuf.
2. Le chemin du projet Streamlit.
3. L'assistant à garder : `POST /assistant` (API collective) ou `POST /api/chat` (le sien).

## Serveurs

- Les quatre serveurs de démo (ports 8100 à 8103) ont été arrêtés à la fin de cette session.
- Ceux de Pixel (8000, 8501, 8888), lancés par cette session, peuvent s'arrêter avec elle. Pour les relancer, voir `pixel_assistant/README.md`.
