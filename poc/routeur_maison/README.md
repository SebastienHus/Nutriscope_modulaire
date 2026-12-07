# Routeur maison : preuve de concept

Essai pour l'architecture micro-services de NutriScope (voir `REFLEXION_ARCHITECTURE_NUTRISCOPE.md`, sections 6 et 7, questions 12 à 16 du pense-bête).

**Question testée :** un seul routeur peut-il servir des modules écrits avec des frameworks différents, **sans réécrire leurs routes et sans leur imposer de conventions** ?

**Réponse :** oui. Le routeur s'adapte aux modules, et son travail principal est d'**uniformiser les erreurs**.

## Ce qu'il y a dedans

```
src/
  modules/                      trois modules volontairement NON conformes
    demo_fastapi/  app.py       FastAPI : préfixe propre /api/v1, lifespan, erreurs JSON FastAPI
    demo_flask/    app.py       Flask (WSGI) : erreurs en HTML, santé sur /sante
    demo_brut/     app.py       sans framework (ASGI à la main) : pas de santé, erreurs en texte, redirection
    */module.toml               description de chaque module, écrite par le script de recensement
  gateway/                      le routeur général
    registry.py                 lit les module.toml → registre des modules
    client.py                   parle à un module : mode local (sans réseau) ou réseau
    errors.py                   LE CŒUR : ramène toute erreur au format commun
    main.py                     l'application FastAPI : une seule route qui relaie
    openapi.py                  un seul Swagger avec les routes de tous les modules
    scan.py                     script de recensement : détecte, sonde, écrit module.toml + docs/routes.md
docs/routes.md                  routes recensées (généré)
tests/                          18 tests
```

Chaque module expose deux versions (`v1`, `v2`), et la `v2` change la forme de la réponse.

## Lancer

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt

# 1. Recenser les modules (écrit les module.toml et docs/routes.md)
PYTHONPATH=src .venv/Scripts/python -m gateway.scan

# 2. Les tests
.venv/Scripts/python -m pytest

# 3a. Mode local : un seul processus, les modules sont appelés sans réseau
.venv/Scripts/python -m uvicorn gateway.main:app --app-dir src --port 8100
#     → http://127.0.0.1:8100/api/health   et   /docs

# 3b. Mode réseau (comme en conteneurs) : un processus par module, puis le routeur
.venv/Scripts/python -m uvicorn modules.demo_fastapi.app:app --app-dir src --port 8101
(cd src && ../.venv/Scripts/python -m flask --app modules.demo_flask.app run --port 8102)
.venv/Scripts/python -m uvicorn modules.demo_brut.app:app --app-dir src --port 8103
GATEWAY_MODE=network \
GATEWAY_URL_DEMO_FASTAPI=http://127.0.0.1:8101 \
GATEWAY_URL_DEMO_FLASK=http://127.0.0.1:8102 \
GATEWAY_URL_DEMO_BRUT=http://127.0.0.1:8103 \
.venv/Scripts/python -m uvicorn gateway.main:app --app-dir src --port 8100
```

En Docker, les variables `GATEWAY_URL_*` sont inutiles : le manifeste contient déjà `http://<module>:8000`, le nom du service.

## À essayer

| Appel au routeur | Le module reçoit | Le routeur renvoie |
|---|---|---|
| `/api/demo_fastapi/api/v2/produits/3017620422003` | `/api/v2/produits/...` | la réponse du module, inchangée, plus les en-têtes `X-Module` et `X-Process-Time-Ms` |
| `/api/demo_fastapi/api/v1/produits/abc` | 422, liste FastAPI | `422 {"detail": "code: String should match pattern ...", "code": "validation_error", "module": "demo_fastapi"}` |
| `/api/demo_flask/v1/scores/000` | 404, page HTML | `404 {"detail": "Aucun score pour 000", "code": "not_found", "module": "demo_flask"}` |
| `/api/demo_brut/v1/substituts/999` | 404, texte brut | `404 {"detail": "aucun substitut pour 999", "code": "not_found", "module": "demo_brut"}` |
| `/api/demo_brut/latest/substituts/3017620422003` | 307 vers `/v2/...` | 307 vers `/api/demo_brut/v2/...` (préfixe ajouté) |
| `/api/inconnu/x` | : | `404 {"code": "not_found", "module": "inconnu"}` |
| `/api/health` | `/health`, `/sante`, ou `/` | `{"status": "ok", "modules": {...}}` |

Un module arrêté donne `503 unavailable` ; un module trop lent donne `504 timeout`. Dans les deux cas, `/api/health` passe à `degraded`.

## Les tests, et pourquoi chacun

| Test | Ce qu'il prouve |
|---|---|
| `test_errors.py` (3 tests) | Le cœur fonctionne sur les trois pièges : la liste de la 422 FastAPI, la page HTML de Flask et un corps vide. |
| `each_module_serves_both_versions_untouched` (×3) | Le routeur ne connaît ni les routes ni les versions. Pour FastAPI, ce test prouve aussi que son `lifespan` a été lancé. |
| `unknown_route_has_the_common_error_format` (×3) | Le **test de conformité** : JSON, HTML ou texte, tout ressort sous la même forme. |
| `module_message_survives_normalization` | La phrase du module arrive jusqu'à l'appelant (vraie page Flask). |
| `redirect_gets_the_module_prefix` | Une redirection ne fait pas sortir l'appelant du routeur. |
| `unknown_module_is_a_404_in_the_same_format` | Les erreurs du routeur lui-même suivent le même format. |
| `health_summarizes_every_module` | Les santés différentes (`/health`, `/sante`, aucune) sont toutes comprises. |
| `swagger_lists_every_module_with_the_common_error` | Le Swagger du routeur montre les routes des trois modules, et décrit les erreurs telles que le routeur les renvoie vraiment. |
| `unreachable_module_gives_503_and_degraded_health` | Un module tombé ne fait pas tomber le routeur. |
| `test_scan.py` (×3) | Le recensement reconnaît chaque module sans aide. |

## À savoir défendre

- **Pourquoi ça marche avec n'importe quel framework :** toute application web Python est une fonction ASGI (async) ou WSGI (sync). Le routeur parle ce format, pas le framework. `demo_brut` le montre : 40 lignes, aucune bibliothèque.
- **Le double système :** `client.py` a une seule méthode `request()`. Derrière, elle utilise soit `httpx.ASGITransport` / `httpx.WSGITransport` (appel direct, sans réseau), soit le réseau. C'est le même mécanisme que le `TestClient` du cours.
- **Ce que le routeur modifie, et ce qu'il ne modifie pas :** il modifie les erreurs (format commun) et l'en-tête `Location`. Il ne touche jamais au contenu des réponses réussies, qui appartient au module et à sa version.
- **Pièges rencontrés pour de vrai :**
  - **`lifespan`** : en local, `ASGITransport` ne démarre pas le module. Le routeur lance donc lui-même le `lifespan` des modules FastAPI/Starlette (`client.enter_lifespan`).
  - **Flask est synchrone** : `WSGITransport` ne marche qu'avec le client synchrone de httpx. L'appel passe donc dans un fil d'exécution (`run_in_threadpool`) pour ne pas bloquer les autres requêtes.
  - **En-têtes de connexion** (`content-length`, `transfer-encoding`…) : ils ne se recopient pas d'une connexion à l'autre.
  - **Lister les routes FastAPI** : `app.routes` a changé de forme en FastAPI 0.165 (routeurs inclus imbriqués). Le recensement lit donc le contrat **OpenAPI**, public et stable, plutôt que les objets internes.
- **Un seul Swagger** (`/docs` du routeur) : le Swagger d'un module ouvert à travers le routeur (`/api/demo_fastapi/docs`) ne marche pas, car sa page charge `/openapi.json` écrit en dur. Le routeur construit donc sa propre description (`openapi.py`) à partir de trois sources :
  - l'OpenAPI publié par le module (FastAPI), avec les chemins préfixés et les schémas renommés `<module>__X` pour éviter les collisions ;
  - les routes trouvées par le recensement (Flask) ;
  - les routes écrites à la main dans le manifeste (module sans framework).

  Les erreurs y sont décrites au format commun, puisque c'est ce que le routeur renvoie vraiment.
- **Limite assumée :** une adresse écrite *dans le contenu* (une page HTML qui fait `fetch("/api/chat")`) ne peut pas être corrigée de l'extérieur. Ce cas relève du front.
- **Révision** si on dépasse une dizaine de modules, s'il faut répartir la charge ou centraliser l'authentification (on regarderait alors Traefik), ou si un module doit être appelé sans passer par le routeur tout en respectant le format commun (on lui ajouterait alors un adaptateur).

## Non couvert par l'essai

- les flux SSE (relayer un flux demande `client.stream(...)`, pas `request(...)`) ;
- les en-têtes répétés comme `Set-Cookie` (le relais les fusionne) ;
- le `lifespan` d'un module ASGI sans framework (le protocole ASGI le permet, mais l'essai ne le lance que pour FastAPI/Starlette) ;
- Docker (prévu ensuite avec le guide micro-services : un conteneur par module, et le routeur en mode `network`).
