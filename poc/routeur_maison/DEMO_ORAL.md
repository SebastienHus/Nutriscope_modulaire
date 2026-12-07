# Démo à l'oral : le routeur maison (5 minutes)

**Lancement :** double-cliquer sur `presenter.bat`. Le script lance les tests (18, verts), puis démarre le routeur et ouvre le Swagger. Le port 8100 doit être libre.

## 1. Le problème (30 s)

> « Chaque module de NutriScope est un micro-service, et chacun est écrit à sa façon. Ici, trois modules volontairement différents : un en FastAPI, un en Flask, un sans aucun framework. Je ne veux réécrire aucune de leurs routes. »

Montrer les trois fichiers `src/modules/*/app.py`, ou la table de `docs/routes.md`.

## 2. Un seul point d'entrée (1 min)

Swagger, `/docs` : les routes des trois modules, chacun dans sa section.

> « Le routeur ne connaît aucune route. Il coupe l'adresse : `/api/demo_flask/v2/scores/…` donne le module `demo_flask` et le chemin `/v2/scores/…`. Le framework du module trouve sa route. »

Essayer `GET /api/demo_fastapi/api/v1/...` puis `/api/v2/...` avec le code `3017620422003`. Ce sont deux versions, avec deux formes de réponse, et le routeur n'a rien fait de spécial.

## 3. Le cœur : les erreurs uniformisées (1 min 30)

Dans le navigateur :
- http://127.0.0.1:8100/api/demo_flask/v1/scores/000 : Flask envoie une page HTML, le routeur rend du JSON.
- http://127.0.0.1:8100/api/demo_brut/v1/substituts/999 : du texte brut devient du JSON.
- http://127.0.0.1:8100/api/demo_fastapi/api/v1/produits/abc : la liste de la 422 FastAPI devient une seule ligne.

> « Même forme partout : `detail`, `code`, `module`, avec le vrai statut HTTP. Le front n'a qu'un seul cas d'erreur à gérer. On s'adapte aux modules, on ne leur impose rien. »

## 4. La santé (30 s)

http://127.0.0.1:8100/api/health

> « Trois façons différentes : `/health`, `/sante`, et aucune route. Le routeur comprend les trois. Docker utilise la même idée pour redémarrer un conteneur malade. »

## 5. Comment c'est possible (1 min)

> « Toute application web Python est une fonction ASGI ou WSGI. Mon routeur parle ce format, pas le framework : c'est le même mécanisme que le `TestClient` du cours. Le même code fonctionne en un seul processus, comme ici, ou en réseau, un conteneur par module : seul le transport httpx change. »

Montrer `src/gateway/client.py` (la méthode `request`) et `src/gateway/errors.py`.

## 6. Les limites, à citer soi-même (30 s)

- Une adresse écrite dans le contenu (une page qui fait `fetch("/api/chat")`) ne se corrige pas de l'extérieur. C'est aussi pourquoi le routeur rassemble son propre Swagger.
- Pas encore de flux SSE.
- Au-delà d'une dizaine de modules, ou pour répartir la charge, on passerait à Traefik.
- Un vrai piège rencontré : FastAPI 0.165 a changé `app.routes`, donc le recensement lit le contrat OpenAPI, public et stable.

## Questions probables

- **Pourquoi pas Traefik ou Kong ?** Le besoin est limité, il n'y a aucun outil de plus à exploiter, et chaque ligne s'explique. Avec un critère de révision clair.
- **Et si un module tombe ?** 503 au format commun, et `/api/health` passe à `degraded`. Le routeur, lui, ne tombe pas (test `unreachable_module…`).
- **Et la performance ?** Un saut de plus par requête. En local il n'y a pas de réseau ; la latence est mesurée dans chaque réponse (`X-Process-Time-Ms`).
