# Plan : NutriScope modulaire, ma version

Feuille de route issue de `REFLEXION_ARCHITECTURE_NUTRISCOPE.md` (le pourquoi) et de la preuve de concept `cours/28. API REST/poc_routeur_maison/` (la preuve que ça marche). État au 07/12/2026.

## Aujourd'hui (07/12) : programme — points 1 à 5 faits, voir PASSATION_SESSION.md

1. Relire le cahier TP par TP, en déduire la liste des modules et y reclasser tout l'existant.
2. Tout découper **tout de suite** en modules (`src/back/<module>/`), comme pour `rag`, `scanner` et l'API REST, en reprenant l'existant collectif à notre sauce.
3. Rendre visible d'un coup d'œil l'**origine** de chaque module : `collectif` (à refaire soi-même à terme) ou `perso`.
4. Mettre notre système de routes partout et améliorer le routeur pour toute l'application.
5. Mettre à jour le Swagger rassemblé (décider : module à part ou dans le routeur).
6. Passer la main pour le Streamlit (contrat de la section 5).

Le découpage tiré du cahier, avec l'origine de chaque module, est dans `PASSATION_SESSION.md`. Il remplace le tableau de la section 3.

## 0. Où on en est

**La preuve de concept est concluante.**
- 18 tests passent.
- Le mode local (un seul processus, sans réseau) et le mode réseau (un processus par module, comme en conteneurs) ont été vérifiés pour de vrai.
- Trois modules écrits de façons différentes (FastAPI, Flask, ASGI à la main) passent derrière un même routeur, sans qu'on réécrive leurs routes.
- Le routeur uniformise les erreurs, résume la santé de tous les modules et rassemble un seul Swagger.
- Non couvert : les flux SSE, Docker, les en-têtes répétés (`Set-Cookie`).

**Le dépôt :**

| Branche | Contenu | Fusionnée dans `develop` ? |
|---|---|---|
| `develop` | TP 21, 22 et 23 collectifs : API `src/nutriscope_api` (ORM, Alembic), front `web/` (nginx + JS), `compose.yml`, `rag` et `scanner` de mon binôme dans `src/nutriscope/` | : |
| `feature/tp18-scanner` (à moi) | `scanner/` autonome (notebooks, tests, docs, paliers 0 et 1) | non, 6 commits d'avance |
| `feature/tp19-rag` (à moi) | `rag/` autonome (index, recherche, évaluation) et l'assistant avec `POST /api/chat` | non, 3 commits d'avance, 27 de retard |
| `feature/tp18-llm-prompt-engineering` (à moi) | travail de prompt sur l'assistant | non |

La branche TP 21-22 prévue n'a pas été créée : `develop` contient déjà ces TP.

## 1. Se détacher du collectif sans le perdre

**Choix : un dépôt GitHub neuf, rempli module par module.** Le dépôt d'équipe y est branché comme source (`remote`), sans jamais être fusionné.

| Option | Pour | Contre |
|---|---|---|
| **Dépôt neuf, module par module (retenu)** | Il ne contient que ce que j'apporte, donc il représente ma vision. Chaque module arrive dans son propre commit, ce qui montre la modularité. Les rendus collectifs restent intacts dans le dépôt d'équipe. | L'historique détaillé des modules n'est pas repris : le commit d'import cite la source à la place. Les nouveautés de l'équipe ne viennent que si je vais les chercher, ce qui est justement voulu. |
| Branche longue dans le dépôt d'équipe | Historique commun gardé. | Elle part de `develop` avec **tout** le collectif dedans, et il faudrait trier ou supprimer au lieu d'ajouter. Elle se mêle aux branches de TP. |
| Fusionner mes branches dans `develop` | : | J'imposerais ma vision à l'équipe, avec deux `rag` et deux `scanner` en conflit. |

**Comment apporter un module**, avec git seulement (aucun outil de plus) :

```bash
# une seule fois, dans le dépôt neuf
git remote add equipe https://github.com/SebastienHus/Nutriscope_team_delegue.git
git fetch equipe            # les branches locales seulement (scanner, rag) : pousser d'abord, ou utiliser le chemin du dossier local comme remote

# pour chaque module : copier UN dossier depuis UNE branche, sans fusion
git checkout equipe/feature/tp18-scanner -- scanner
git mv scanner src/back/scanner
git commit -m "feat(scanner): import depuis equipe/feature/tp18-scanner@714bdfc"
```

- **Traçabilité** : le message de commit cite la branche et le commit d'origine. Le dépôt d'équipe reste consultable pour l'historique détaillé.
- **Mise à jour** : la même commande reprend la dernière version d'un module de l'équipe, quand je le décide.
- **À l'oral** : le dépôt d'équipe montre le travail collectif, le dépôt neuf montre ma vision. Les deux liens se complètent.

**Révision :** si l'équipe adopte l'organisation modulaire, le dépôt neuf devient le dépôt commun.

## 2. L'organisation visée

```
src/
  front/                    Streamlit : ne parle QU'AU routeur (TP 24)
  back/
    gateway/                routeur général, repris de la preuve de concept
    <module>/               un micro-service
      module.toml           sa description (écrite par le recensement, corrigeable à la main)
      app.py                ses routes, dans le framework qu'il veut
      tests/  notebooks/  docs/adr/
jobs/                       traitements par lot, sans routes (préparation des données)
poc/routeur_maison/         la preuve de concept, isolée (section 6)
docs/adr/                   décisions transverses (API, architecture)
compose.yml                 un conteneur par module, plus le routeur
```

**Tout ne devient pas un micro-service.** Ne deviennent des services que les modules appelés au moment d'une requête. Le reste devient un job (lancé une fois, comme `llm-init` dans le compose) ou une bibliothèque importée par un service. C'est un point à défendre : un micro-service a un coût (réseau, conteneur, santé), qui se justifie seulement s'il répond à des requêtes.

## 3. Inventaire des modules

| Module | Source | État | Type | Action |
|---|---|---|---|---|
| `gateway` | preuve de concept | prêt | service | copier `src/gateway` et ses tests |
| `produits` (produits, score, substituts, assistant TP 23) | collectif : `src/nutriscope_api` | fonctionne, testé | service | **brancher tel quel** (manifeste seul, entrypoint `nutriscope_api.main:app`) |
| `scanner` | **moi** : `feature/tp18-scanner`, `scanner/` | avancé, pas de route | service | copier, puis écrire `app.py` (les routes) |
| `rag` | **moi** : `feature/tp19-rag`, `rag/` | avancé, pas de route | service | copier, puis écrire `app.py` ; comparer avec `src/nutriscope/rag` collectif et garder le mien |
| `assistant` | collectif, plus mes ajouts tp19 et tp18-llm | fonctionne | service | décider : celui de `nutriscope_api` (`POST /assistant`) ou le mien (`POST /api/chat`) |
| `classification`, `clustering`, `image` | collectif | à évaluer | service ou bibliothèque | plus tard, au cas par cas |
| préparation des données (`cleaning`, `create_database`, `load_lot`, `pipeline`, `eda`, `report`, `figures`) | collectif | stable | **job** | `jobs/`, aucune route |
| front | collectif : `web/` (JS) ; moi : Streamlit (autre VS Code) | : | front | `src/front` = mon Streamlit ; `web/` laissé à `develop` |

**Le principe clé :** un module pas encore déplacé se branche quand même. Son dossier `src/back/<module>/` peut ne contenir **que** son `module.toml`, avec un `entrypoint` qui pointe vers l'ancien emplacement. On déplace le code plus tard, quand on y touche. La migration est donc progressive, et le routeur fonctionne dès le premier jour sur le vrai code.

## 4. Les étapes, dans l'ordre

1. **Dépôt neuf.** Squelette de la section 2, `README`, `.gitignore`, ce plan et la fiche de réflexion. Remote `equipe`. Premier commit.
2. **Routeur et preuve de concept.** Deux commits séparés :
   - `gateway/` copié dans `src/back/gateway/`, avec ses tests (le registre lit `src/back/*/module.toml`) ;
   - la preuve de concept copiée telle quelle dans `poc/routeur_maison/`.
3. **Brancher l'existant sans le réécrire.** Importer `src/nutriscope_api` depuis `equipe/develop` (avec ce dont il dépend), l'ajouter comme module `produits` par son seul manifeste, puis lancer le recensement. Résultat attendu : `/api/produits/...` et le `/docs` rassemblé fonctionnent sur le **vrai** code collectif. C'est la meilleure preuve à l'oral.
4. **Contrat pour le front.** Écrire `docs/contrat-front.md` (section 5), puis faire appeler le routeur par Streamlit, et seulement lui.
5. **Mes modules**, un commit d'import chacun. Copier `scanner/` et `rag/` dans `src/back/`, et écrire pour chacun un `app.py` mince (des routes qui appellent le code existant), avec 2 ou 3 tests pertinents par route.
6. **Docker.** Un conteneur par module et le routeur en mode `network`, d'après mon guide micro-services. On part du `compose.yml` de `develop` (base, Ollama, Chroma déjà décrits).
7. **ADR API** (numéro suivant ceux de `develop`) : comparaison des trois niveaux (TP de base, ORM + Pydantic, version complète), des architectures A/B/C, de la décision B avec le routeur maison, et du « on s'adapte aux modules ».
8. **Notebooks pas à pas**, guidés par les questions du pense-bête de la fiche de réflexion.
9. **Au fil de l'eau :** déplacer les modules collectifs dans `src/back/` quand on les touche (section 3).

## 5. Contrat pour le front Streamlit

À donner tel quel au VS Code du front :

- **Une seule adresse**, `GATEWAY_URL` : `http://127.0.0.1:8100` en développement, `http://gateway:8000` sous Docker.
- **Routes :**
  - toutes les routes des modules : `/api/<module>/...` ;
  - liste des modules : `/api/modules` ;
  - état de tous les modules : `/api/health` ;
  - documentation : `/docs`.
- **Erreurs :** toujours `{"detail", "code", "module"}`, avec le vrai statut HTTP. Côté Streamlit, **un seul** gestionnaire d'erreurs suffit : afficher `detail`, avec un message dédié pour `unavailable` (503) et `timeout` (504).
- **En-têtes de chaque réponse :** `X-Module` et `X-Process-Time-Ms`, la latence demandée au TP 23, affichable telle quelle.
- **Pour avancer tout de suite :** le front peut viser le routeur de la preuve de concept pour construire sa gestion d'erreurs, avant que les vrais modules soient branchés.

## 6. La preuve de concept pour l'oral

- **Isolée.** Elle a son dossier, son environnement Python et ses dépendances. Rien ne l'importe. Dans le dépôt neuf, elle vit dans `poc/routeur_maison/`, hors des tests principaux et hors du compose.
- **Présentation.** Un double-clic sur `presenter.bat` lance le routeur et les trois modules en un seul processus, puis ouvre le Swagger. Le déroulé de 5 minutes est dans `DEMO_ORAL.md`.

## 7. Points ouverts

- Assistant : celui de l'API collective ou le mien ?
- Le chemin du projet Streamlit, pour l'aligner sur le contrat de la section 5.
- Le nom du dépôt neuf, et son emplacement local (à côté de `Nutriscope_team_delegue`).
- Mes branches `tp18-scanner`, `tp19-rag` et `tp18-llm-prompt-engineering` ne sont pas sur GitHub. Deux choix : les pousser, ou utiliser le dossier local comme source (`git remote add equipe ../Nutriscope_team_delegue`), ce qui marche sans rien pousser.
- `REFLEXION_ARCHITECTURE_NUTRISCOPE.md` et ce plan ne sont commités nulle part : ils partiront dans le dépôt neuf.
