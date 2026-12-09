# Routes recensées

Généré par `python -m gateway.scan`. Ne pas modifier à la main.

## cadrage

Framework : fastapi · santé : /health · erreurs natives : json

| Méthodes | Chemin dans le module | Adresse via le routeur |
|---|---|---|
| GET | `/health` | `/api/cadrage/health` |
| GET | `/sommaire` | `/api/cadrage/sommaire` |
| GET | `/sections/{section}/documents/{document}` | `/api/cadrage/sections/{section}/documents/{document}` |
| GET | `/images/{nom}` | `/api/cadrage/images/{nom}` |
| GET | `/fichiers/{nom}` | `/api/cadrage/fichiers/{nom}` |

## chat

Framework : fastapi · santé : aucune (vivant s'il répond) · erreurs natives : json

| Méthodes | Chemin dans le module | Adresse via le routeur |
|---|---|---|
| POST | `/api/chat` | `/api/chat/api/chat` |
| GET | `/api/produits` | `/api/chat/api/produits` |

## dossier

Framework : fastapi · santé : /health · erreurs natives : json

| Méthodes | Chemin dans le module | Adresse via le routeur |
|---|---|---|
| GET | `/health` | `/api/dossier/health` |
| GET | `/carte` | `/api/dossier/carte` |
| GET | `/conformite` | `/api/dossier/conformite` |
| GET | `/projet` | `/api/dossier/projet` |
| GET | `/regles` | `/api/dossier/regles` |
| GET | `/textes/{texte}/articles/{numero}` | `/api/dossier/textes/{texte}/articles/{numero}` |
| GET | `/fiches/{identifiant}` | `/api/dossier/fiches/{identifiant}` |
| GET,POST | `/verification` | `/api/dossier/verification` |

## labo

Framework : fastapi · santé : /health · erreurs natives : json

| Méthodes | Chemin dans le module | Adresse via le routeur |
|---|---|---|
| GET | `/health` | `/api/labo/health` |
| GET | `/chapitres` | `/api/labo/chapitres` |
| GET | `/chapitres/{chapitre}/etapes/{etape}` | `/api/labo/chapitres/{chapitre}/etapes/{etape}` |
| GET | `/figures/{chapitre}/{n}` | `/api/labo/figures/{chapitre}/{n}` |

## produits

Framework : fastapi · santé : /health/live · erreurs natives : json

| Méthodes | Chemin dans le module | Adresse via le routeur |
|---|---|---|
| GET | `/health/live` | `/api/produits/health/live` |
| GET | `/health/ready` | `/api/produits/health/ready` |
| GET | `/health/latency` | `/api/produits/health/latency` |
| GET | `/api/v1/products` | `/api/produits/api/v1/products` |
| GET | `/api/v1/products/{code}` | `/api/produits/api/v1/products/{code}` |
| GET | `/api/v1/products/{code}/score` | `/api/produits/api/v1/products/{code}/score` |
| GET | `/api/v1/products/{code}/substitutes` | `/api/produits/api/v1/products/{code}/substitutes` |
| POST | `/api/v1/assistant` | `/api/produits/api/v1/assistant` |

## rag

Framework : fastapi · santé : /health · erreurs natives : json

| Méthodes | Chemin dans le module | Adresse via le routeur |
|---|---|---|
| GET | `/health` | `/api/rag/health` |
| GET | `/ready` | `/api/rag/ready` |
| GET | `/recherche` | `/api/rag/recherche` |
| POST | `/reponse` | `/api/rag/reponse` |

## scanner

Framework : fastapi · santé : /health · erreurs natives : json

| Méthodes | Chemin dans le module | Adresse via le routeur |
|---|---|---|
| GET | `/health` | `/api/scanner/health` |
| POST | `/etiquettes` | `/api/scanner/etiquettes` |
