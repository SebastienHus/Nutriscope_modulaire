# Routes recensées

Généré par `python -m gateway.scan`. Ne pas modifier à la main.

## demo_brut

Framework : asgi · santé : aucune (vivant s'il répond) · erreurs natives : texte

| Méthodes | Chemin dans le module | Adresse via le routeur |
|---|---|---|
| GET | `/v1/substituts/{code}` | `/api/demo_brut/v1/substituts/{code}` |
| GET | `/v2/substituts/{code}` | `/api/demo_brut/v2/substituts/{code}` |
| GET | `/latest/substituts/{code}` | `/api/demo_brut/latest/substituts/{code}` |

## demo_fastapi

Framework : fastapi · santé : /health · erreurs natives : json

| Méthodes | Chemin dans le module | Adresse via le routeur |
|---|---|---|
| GET | `/api/v1/produits/{code}` | `/api/demo_fastapi/api/v1/produits/{code}` |
| GET | `/api/v2/produits/{code}` | `/api/demo_fastapi/api/v2/produits/{code}` |
| GET | `/health` | `/api/demo_fastapi/health` |

## demo_flask

Framework : flask · santé : /sante · erreurs natives : html

| Méthodes | Chemin dans le module | Adresse via le routeur |
|---|---|---|
| GET | `/v1/scores/{code}` | `/api/demo_flask/v1/scores/{code}` |
| GET | `/v2/scores/{code}` | `/api/demo_flask/v2/scores/{code}` |
| GET | `/sante` | `/api/demo_flask/sante` |
