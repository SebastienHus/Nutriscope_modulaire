# Front Streamlit NutriScope (TP 24)

L'application de démonstration. **Elle ne parle qu'au routeur** (`GATEWAY_URL`) : ni base, ni modèle,
ni adresse de module. C'est la règle d'architecture du TP 24, vérifiée par `tests/test_front.py`.

## Lancer

```bash
# 1. le routeur, depuis la racine du dépôt (GATEWAY_PROFILS=demo pour voir le Labo)
GATEWAY_PROFILS=demo PYTHONPATH=src/back .venv/Scripts/python -m uvicorn gateway.main:app --port 8100 --app-dir src/back

# 2. le front, depuis src/front (pour que Streamlit trouve .streamlit/config.toml, le thème)
cd src/front
../../.venv/Scripts/python -m streamlit run app.py          # http://localhost:8501
```

Autre routeur : `GATEWAY_URL=http://autre-hote:8100`. Sous Docker : `GATEWAY_URL=http://gateway:8000`.

## Organisation

| Fichier | Rôle |
|---|---|
| `app.py` | construit le menu d'après le back, puis lance la page choisie |
| `api.py` | **le seul fichier qui fait du HTTP** : `appeler()` rend toujours une `Reponse`, jamais d'exception |
| `ui.py` | couleurs du TP 18, écrans d'erreur, bandeau « partiel », badge Nutri-Score |
| `generiques.py` | pages fabriquées d'après les réponses : un chapitre Labo, une route « à venir » |
| `views/assistant.py` | **Poser une question** : le module `chat` (mis en avant), `POST /api/chat/api/chat` |
| `views/produit.py` | **Chercher un produit** : nom (via `rag/recherche`) ou code-barres → fiche, score expliqué, alternatives |
| `views/scanner.py` | **Lire une étiquette** : `POST /api/scanner/etiquettes` |
| `.streamlit/config.toml` | le thème : vert `#2e7d32`, fond crème `#fffaf0`, vert clair `#e8f5e9` |

Le dossier s'appelle `views/` et pas `pages/` : `pages/` est réservé par Streamlit (ancienne navigation automatique).

## Le menu n'est jamais écrit en dur

| Section | D'où elle vient |
|---|---|
| NutriScope | les trois pages ci-dessus, l'assistant en premier |
| À venir | `GET /api/modules` → chaque route `planned` d'un module devient une page |
| Labo : comment ça marche | seulement si `GET /api/health` dit `"labo": "ok"` ; une page par chapitre de `GET /api/labo/chapitres` |

## Quel écran pour quelle réponse

| Réponse du routeur | Écran |
|---|---|
| 2xx | la page |
| 2xx + `X-Implementation: partial` | la page + bandeau 🧩 (le texte vient de `GET /api/modules` → `partial`) |
| 501 `not_implemented` | 🚧 « Pas encore implémenté » + `detail` |
| 503, 504, routeur injoignable | 🔌 « Service momentanément indisponible » + `detail` |
| autre erreur | `detail` en rouge |

## Tests

```bash
.venv/Scripts/python -m pytest src/front/tests -q      # depuis la racine du dépôt
```

Ils vérifient la règle d'architecture, le choix de l'écran (501, partiel, routeur absent) avec un faux
routeur (`httpx.MockTransport`), et que chaque page s'affiche sans routeur (pas d'écran blanc).
