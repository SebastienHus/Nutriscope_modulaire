# Réflexion architecture NutriScope

Fiche de travail (01/12/2026) : où on en est, ce qu'on a décidé, ce qui reste à trancher.
Elle sert de pense-bête et alimentera les ADR et les notebooks de justification.

## 1. Ce qui est décidé

| Sujet | Décision | Pourquoi |
|---|---|---|
| Branches | `feature/tp19-rag` → nouvelle branche TP 21-22 → nouvelle branche TP 23 créée depuis la 21-22. Fusion de toutes les branches en cours ce soir. | Repartir de notre propre travail, dans l'ordre des TP. |
| Nom de la branche TP 23 | À choisir : `feature/tp23-api` existe déjà sur le dépôt distant (branche du coéquipier). | Éviter de confondre les deux branches au moment de la fusion. |
| Architecture | **Micro-services** : chaque module est un service autonome qui expose ses propres routes. | Chaque module doit pouvoir resservir dans un autre projet. |
| Notebooks de l'API | `TestClient` avec de faux objets (sans Docker), et un dernier notebook branché sur la stack Docker réelle. | Des notebooks rejouables partout, plus une preuve sur la vraie stack. |
| Tests | Uniquement les cas pertinents : 2 ou 3 par route quand ils existent vraiment, jamais de tests artificiels. | Un test doit vérifier quelque chose de distinct. |
| ADR de l'API | Comparer les trois paliers vus en cours : **basique** (le minimum du TP 23), **ORM + Pydantic**, **complète** (api/002 et le projet Pixel). | Décision argumentée, pas seulement le minimum. |
| Routeur général | **Solution maison** : FastAPI + httpx + manifeste TOML (section 6). Pas de Traefik, Kong ni Connexion. | Tout doit pouvoir être expliqué et défendu en présentation de certification : pas d'outil en plus à maîtriser. |

## 2. L'arborescence visée

```
src/
├── front/                  l'interface (TP 24) : ne parle qu'au routeur général
└── back/
    ├── rag/                un module = un micro-service
    │   ├── module.toml     sa fiche d'identité : framework, point d'entrée, versions (voir 4.2)
    │   ├── app.py          son application web et ses routes /v1, /v2
    │   ├── ...             son code métier
    │   ├── tests/          ses tests
    │   ├── notebooks/      ses notebooks
    │   └── docs/adr/       ses ADR (selon le type de module)
    ├── scanner/
    ├── substitution/
    └── ...
```

Point de départ : `rag/` a déjà ses propres `tests/`, `notebooks/` et `docs/` : c'est le premier module qui suit ce modèle.

**Impact à prévoir :** `src/nutriscope/` est aujourd'hui un seul paquet. Le découper en `src/back/<module>/` change les imports, le `pyproject.toml`, les Dockerfiles et les chemins des tests. À faire **après** la fusion de ce soir, pas pendant.

## 3. Le problème à résoudre

Chaque module expose ses routes, mais chaque framework a sa convention :

| | FastAPI | Flask | Litestar | Sans framework |
|---|---|---|---|---|
| Déclarer une route | `@router.get("/x")` | `@bp.get("/x")` (Blueprint) | `@get("/x")` dans un `Router` | un `if path == "/x"` dans la fonction de l'application |
| Regrouper | `APIRouter(prefix=...)` | `Blueprint(url_prefix=...)` | `Router(path=..., route_handlers=[...])` | à la main |
| Valider | Pydantic, automatique | à la main, ou extension (apiflask) | msgspec ou Pydantic, automatique | à la main |
| Documentation | OpenAPI générée | extension (apiflask, flask-smorest) | OpenAPI générée | à écrire |
| Interface serveur | **ASGI** | **WSGI** | **ASGI** | ASGI ou WSGI |

On veut :
1. ne pas réécrire les routes d'un module pour l'intégrer ;
2. faire cohabiter des modules écrits avec des frameworks différents ;
3. un routeur général qui trouve tout seul les routes de chaque module ;
4. plusieurs versions d'API par module (`v1`, `v2`).

## 4. Ce qui existe déjà

Aucun outil ne fait tout d'un coup, mais chaque morceau a une solution standard. L'idée clé : **le routeur général n'a pas besoin de connaître les routes une par une**. Il lui suffit de savoir *où brancher* l'application entière de chaque module.

### 4.1. Le point commun de tous les frameworks Python : ASGI et WSGI

Toute application FastAPI, Flask, Litestar, Django ou écrite à la main est, au bout du compte, **une seule fonction** au format WSGI (synchrone : Flask, Django) ou ASGI (asynchrone : FastAPI, Litestar, Starlette). C'est l'interface universelle que vous cherchez, et elle existe depuis 2003 (WSGI, PEP 3333).

Conséquence : un routeur général peut **monter** l'application d'un module sous un préfixe, sans lire ni réécrire ses routes :

```python
router.mount("/api/rag", rag_app)                    # module ASGI (FastAPI, Litestar…) : tel quel
router.mount("/api/scanner", WSGIMiddleware(flask_app))  # module WSGI (Flask) : un adaptateur (a2wsgi)
```

Tout ce qui arrive sur `/api/rag/...` est transmis au module, qui le traite avec ses propres conventions.

### 4.2. Trouver les modules sans les déclarer à la main

| Mécanisme | Ce que c'est | Pour NutriScope |
|---|---|---|
| **Fichier manifeste** (`module.toml`) | chaque module déclare son nom, son framework, son point d'entrée, ses versions ; un script parcourt `src/back/*/module.toml` | votre idée ; simple et lisible |
| **Points d'entrée Python** (*entry points*, `importlib.metadata`) | le module déclare dans son `pyproject.toml` : « je suis un module NutriScope, mon application est ici » ; tout module **installé par pip** est trouvé, où qu'il soit | le standard des plugins Python (pytest, Flask) ; c'est ce qui rend un module **réutilisable dans un autre projet** |

Exemple de manifeste :

```toml
[module]
name = "rag"
framework = "fastapi"              # fastapi | flask | litestar | asgi | wsgi
entrypoint = "back.rag.app:app"    # où trouver l'application
versions = ["v1", "v2"]            # préfixes /v1 et /v2 gérés par le module lui-même
health = "/health"
openapi = "/openapi.json"          # vide si le module n'en produit pas
```

### 4.3. Un contrat commun : OpenAPI

Pour que tous les modules « se ressemblent » vus de l'extérieur, le contrat commun est le document **OpenAPI** de chaque module :

- FastAPI et Litestar le génèrent seuls ; Flask avec `apiflask` ou `flask-smorest` ; un module sans framework fournit un fichier écrit à la main.
- Le routeur général fusionne ces documents : **une seule page `/docs`** pour toute l'application.
- Approche inverse, « contrat d'abord » : **Connexion** (bibliothèque Python) part d'un fichier OpenAPI et branche les fonctions Python dessus, sous Flask comme en ASGI. Les routes sont alors écrites **une fois, dans le contrat**, quel que soit le framework.

### 4.4. Hors du processus : les passerelles d'API

Quand chaque module tourne dans **son propre conteneur** (micro-services au sens strict), le point commun devient HTTP lui-même, et le routeur général est une **passerelle** :

| Outil | Découverte des modules | Remarque |
|---|---|---|
| **nginx** (déjà dans la stack) | non : configuration écrite à la main ou générée par notre script | le plus simple |
| **Traefik** | **oui** : chaque conteneur déclare ses routes par des *labels* Docker, Traefik les découvre seul | le plus proche de « passer les modules au crible » |
| Kong, KrakenD | importent des documents OpenAPI | plus lourds, pensés pour la production |
| Dapr | appel de service par nom, tous langages confondus | quand on mélange Python, Java… |

### 4.5. Les versions

Chaque module gère ses versions à l'intérieur de son préfixe : `/api/rag/v1/...` et `/api/rag/v2/...`. Le routeur général ne fait que monter `/api/rag`. Un module peut faire évoluer sa `v2` sans que les autres ne changent.

## 5. Proposition : un seul manifeste, deux façons de lancer

Le même `module.toml` sert dans les deux modes ; seul le routeur général change :

| | Mode « un processus » (développement, notebooks, tests) | Mode « conteneurs » (micro-services, Docker) |
|---|---|---|
| Routeur général | une petite application ASGI qui **monte** chaque module (4.1) | nginx ou Traefik, configuré à partir des manifestes |
| Appel d'un module | dans le même processus, sans réseau | HTTP entre conteneurs |
| Lancer | `uvicorn back.router:app` | `docker compose up` |
| Atout | rapide, testable avec `TestClient` | modules isolés, déployables et dimensionnables un par un |
| Limite | un module qui plante ou bloque gêne les autres ; Flask (WSGI) passe par un fil d'exécution | réseau, délais d'attente, pannes partielles, plus de configuration |

Le script « en amont » lit les manifestes et :
1. monte les modules (mode un processus) ou écrit la configuration de la passerelle (mode conteneurs) ;
2. liste les routes réelles de chaque module (chaque framework sait les énumérer : `app.routes` pour FastAPI et Litestar, `app.url_map` pour Flask) et les compare à ce que le manifeste annonce ;
3. fusionne les documents OpenAPI en une seule documentation.

Ce qui reste **à notre charge** quel que soit l'outil : un format d'erreur commun (`{"detail": ..., "code": ...}`), la route `/health` dans chaque module, et l'authentification au niveau du routeur général. Aucun framework ne les impose aux autres : ce sont des **conventions d'équipe**, vérifiées par des tests de contrat.

## 6. La solution retenue : maison, avec les outils du cours

Les sections 4 et 5 recensent ce qui existe. On retient une version **maison**, construite uniquement avec ce que le cours nous a appris : FastAPI, httpx, et `tomllib` (inclus dans Python).

**Pièce 1 : le manifeste** `module.toml` de chaque module (exemple en 4.2), avec en plus `interface = "asgi" | "wsgi"` et `url = "http://<module>:8000"` pour le mode conteneurs.

**Pièce 2 : le routeur général, une seule route qui relaie.**

```python
@app.api_route("/api/{module}/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def forward(module: str, path: str, request: Request):
    # 1. trouver le module dans le registre (construit depuis les manifestes) → sinon 404
    # 2. renvoyer la requête telle quelle au module avec httpx → injoignable : 503 au format commun
    # 3. rendre la réponse du module ; seules les erreurs sont remises au format commun (pièce 4)
```

Le routeur ne connaît aucune route des modules : `/api/rag/v2/search` est transmis au module `rag` sous la forme `/v2/search`. Chaque module garde son framework, ses conventions et ses versions. Un module qui a déjà son propre préfixe le garde : `POST /api/chat` de l'assistant s'appelle `/api/assistant/api/chat`.

**Pièce 3 : le double système, avec httpx seulement.** Le même code envoie la requête :

| Mode | Transport httpx | Quand |
|---|---|---|
| Conteneurs | le réseau, vers `url` du manifeste | stack Docker (micro-services) |
| Local | `httpx.ASGITransport(app=...)` (FastAPI, module sans framework) ou `httpx.WSGITransport(app=...)` (Flask) : appel direct de l'application, sans réseau | notebooks, tests (le `TestClient` du cours repose sur le même mécanisme) |

**Pièce 4 : on s'adapte aux modules, pas l'inverse** (décision du 01/12, question 14). Aucune convention n'est imposée aux modules ; c'est le routeur qui compense, au même endroit pour tous :

| Écart possible d'un module | Ce que fait le routeur |
|---|---|
| Routes avec leur propre préfixe (`/api/chat`) | rien : le chemin après le nom du module est transmis tel quel |
| Erreurs en HTML (Flask) ou sans `code` | remet les réponses d'erreur (≥ 400) au format commun `{"detail", "code", "module"}` ; les réponses réussies passent sans retouche |
| Pas de `/health` | utilise le chemin donné par le manifeste ; sinon, le module est vivant s'il répond, même par une 404 |
| Démarrage par `lifespan` (l'assistant charge son catalogue) | en local, le routeur lance lui-même le `lifespan` de chaque module à son propre démarrage |
| Redirections vers une adresse sans préfixe | réécrit l'en-tête `Location` en ajoutant `/api/<module>` |

**Limite assumée :** une adresse écrite *dans le contenu* (la page de l'assistant appelle `fetch("/api/chat")` en dur) ne peut pas être corrigée de l'extérieur. Ce cas relève du front : la page part dans `src/front` et appelle l'adresse du routeur.

**Le script de recensement** (« passer les modules au crible ») ne sert pas au routage : il charge chaque module, **détecte** son framework (objet FastAPI, objet Flask ou simple fonction ASGI/WSGI), liste ses vraies routes (`app.routes` pour FastAPI, `app.url_map` pour Flask), sonde `/health` et une route inconnue (erreur en JSON ou en HTML ?), puis **écrit ou complète le `module.toml`** et génère `docs/routes.md`. Il n'écrit dans le module que ce fichier de description, jamais du code ; on peut le corriger à la main.

**À savoir défendre :**

- ASGI ou WSGI, en une phrase : toute application web Python est une fonction à l'un de ces deux formats (asynchrone ou synchrone) ; c'est pour ça qu'un routeur peut lui parler sans connaître son framework.
- Pourquoi pas Traefik ou Kong : besoin limité, aucun outil de plus à exploiter, chaque ligne s'explique. **Révision** si on dépasse une dizaine de modules, ou s'il faut répartir la charge ou centraliser l'authentification.
- Les pièges, à citer soi-même :
  - en local, `ASGITransport` ne déclenche pas le démarrage du module (`lifespan`) : le routeur doit le lancer lui-même ;
  - Flask est synchrone : son appel passe par un fil d'exécution ;
  - relayer un flux SSE demande un traitement à part.

## 7. Le test prévu (preuve de concept)

Trois modules jouets, même fonctionnalité, conventions différentes :

| Module | Framework | Pour voir |
|---|---|---|
| `demo_fastapi` | FastAPI | `APIRouter`, Pydantic, OpenAPI automatique |
| `demo_flask` | Flask | `Blueprint`, une application WSGI (synchrone) |
| `demo_brut` | aucun : une fonction ASGI écrite à la main | ce que les frameworks font à notre place |

Pas de troisième framework (Litestar par exemple) : il ajouterait une convention à défendre sans rien prouver de plus que `demo_brut`.

Chacun expose **deux versions** (`/v1` et `/v2`, la `v2` changeant la forme de la réponse). Ils sont volontairement **non conformes**, chacun à sa façon, pour prouver que le routeur s'adapte : `demo_flask` répond ses erreurs en HTML, `demo_brut` n'a pas de `/health`, `demo_fastapi` a son propre préfixe et un `lifespan`. Le **routeur général** les découvre par leur `module.toml` et permet d'appeler n'importe quel module : `/api/<module>/<version>/...`.

## 8. Pense-bête : les questions posées

Elles serviront de fil aux justifications des notebooks.

1. Le projet `pixel_assistant` du cours est-il lié à NutriScope ? Non : c'est un exemple du cours qui prépare le TP 23 ; il sert de modèle.
2. Démarre-t-on l'API depuis le notebook, ou l'API reste-t-elle toujours active ? Les deux : `TestClient` dans les notebooks, la stack Docker active pour le dernier.
3. Faut-il un dossier de tests pour les routes ? Oui, un par module ; les notebooks n'en montrent que des extraits.
4. Doit-on montrer des tests dans les notebooks ? Oui, les 2 ou 3 cas pertinents d'une route, pour expliquer.
5. Tout passer en API REST avec routeurs, ou autre chose ? Comparaison des options (ADR) : pas d'API, Streamlit seul, `main.py` unique, REST en routeurs, traitement par lot (batch), flux SSE ou file de messages.
6. Quelle est la version « complète » de l'API ? Celle du cours api/002 et du projet Pixel : authentification, tests, latence, versions, santé, SSE.
7. Quel impact si l'API n'est pas branchée directement sur le code NutriScope (micro-services) ? Plus de réseau, de contrats et de configuration, en échange de modules isolés et réutilisables.
8. Peut-on avoir un double système ? Oui : un même manifeste, un mode un processus et un mode conteneurs (section 5).
9. Comment faire cohabiter FastAPI, Flask et d'autres sans réécrire les routes ? Monter les applications entières via ASGI ou WSGI ; contrat commun OpenAPI (section 4).
10. Existe-t-il un outil qui fait tout ça ? Pas un seul, mais des briques standard : ASGI/WSGI, *entry points*, OpenAPI, Connexion, Traefik.
11. Pourquoi une solution maison plutôt que ces outils ? Pour tout maîtriser et pouvoir tout défendre en certification ; on la construit avec FastAPI et httpx, déjà vus en cours (section 6).
12. Si je passe une route du rag au routeur, va-t-il la trouver, quel que soit le framework ? Le routeur ne cherche pas la route : il coupe l'adresse (`/api/rag/v1/search` → module `rag`, chemin `/v1/search`) et transmet la requête entière ; c'est le framework du module qui trouve sa route. L'écriture des routes est libre, la façon de répondre ne l'est pas. Le module doit être une application ASGI ou WSGI et respecter quatre conventions : des routes déclarées depuis sa racine (sans `/api/rag`), le format d'erreur commun (Flask répond en HTML par défaut), une route `/health`, et la prise en compte de son préfixe pour les liens et redirections qu'il fabrique (`root_path` en ASGI, `SCRIPT_NAME` en WSGI ; httpx sait transmettre les deux).
13. Est-ce le module API (le routeur) qui implémente ces quatre conventions ? Non, surtout chaque module ; le routeur transmet sans modifier. Lui : couper l'adresse, transmettre le préfixe (`root_path`/`script_name` en local, en-tête `X-Forwarded-Prefix` en conteneurs), répondre au format commun pour ses propres erreurs (404 module inconnu, 503 injoignable), interroger les `/health`. Garde-fou : un test de conformité commun, lancé sur chaque module trouvé par les manifestes (`/health` répond 200 ; une route inconnue renvoie une erreur JSON au format commun).
14. Imposer les conventions aux modules, ou s'adapter à eux ? S'adapter : les modules existants restent tels quels. Deux options étudiées : (1) tout gérer depuis le routeur ; (2) un script qui installe dans chaque module un adaptateur (une enveloppe autour de l'application, sans toucher aux routes). Retenue : **(1)**, avec un script qui n'installe dans chaque module que sa description (`module.toml`). L'option (2) copierait le même code dans chaque module (à resynchroniser à chaque correction), changerait leur commande de lancement, et ne règle pas mieux la seule limite réelle (les adresses écrites dans le contenu). **Révision** si un module doit être appelé directement, sans passer par le routeur, tout en respectant le format commun. La réponse 13 est donc remplacée : le test de conformité appelle chaque module **à travers le routeur** et vérifie que la réponse est au format commun, quel que soit le module.
15. Où est le cœur du travail du routeur ? Intercepter les réponses d'erreur (≥ 400) de tous les modules et les rendre identiques `{"detail", "code", "module"}`, en lisant ce que chaque framework renvoie (JSON FastAPI avec `detail`, JSON maison, HTML de Flask, texte). Les réponses réussies ne sont pas enveloppées : leur forme appartient au module et à sa version (`v1`/`v2`).
16. Que fait `/health` ? Répond vite « je suis vivant » (`200 {"status": "ok"}`), sans travail lourd. Sert à Docker (`healthcheck`, `depends_on: service_healthy`, redémarrage), au routeur (savoir qu'un module est tombé et répondre 503 tout de suite) et à `/api/health` qui résume l'état de tous les modules. Deux niveaux possibles : vivant (le processus répond) et prêt (ses dépendances — Chroma, Ollama, base — répondent).

## 9. Questions ouvertes

- ~~Où vit la preuve de concept ?~~ Faite le 01/12 à part, dans `cours/28. API REST/poc_routeur_maison/` (17 tests, modes local et réseau vérifiés ; voir son README).
- Le découpage de `src/nutriscope/` en `src/back/<module>/` : quand, et dans quelle branche ?
