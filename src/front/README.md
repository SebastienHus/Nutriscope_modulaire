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
| `app.py` | construit le menu et les vignettes d'après le back, la connexion, puis lance la page choisie |
| `passerelle.py` | **le seul fichier qui fait du HTTP** : `appeler()` rend toujours une `Reponse`, jamais d'exception (ne pas l'appeler `api.py` : le nom percute le dossier `api` des tests du back) |
| `ui.py` | couleurs du TP 18, écrans d'erreur, bandeau « partiel », badge Nutri-Score, mode dev (écran ordinateur seulement : le téléphone ira dans l'app mobile, `FICHE_EVOLUTION_MOBILE.md`) |
| `comptes.py` | connexion **provisoire** (utilisateur / admin), lue dans `.streamlit/secrets.toml` |
| `navigation.py` | la liste des modes, déposée par `app.py`, lue par l'accueil pour dessiner les vignettes |
| `generiques.py` | pages fabriquées d'après les réponses : un chapitre Labo, une route « à venir » |
| `views/accueil.py` | **Accueil** (schéma ordinateur), une fonction par zone : `vignettes()` (une par mode) et `conversation()` (assistant `chat`, `POST /api/chat/api/chat`) |
| `views/produit.py` | **Chercher un produit** (fiche du schéma) : nom ou code-barres (`GET /api/chat/api/produits`) → LETTRE \| ALTERNATIVE, puis compléments |
| `views/scanner.py` | **Lire une étiquette** : `POST /api/scanner/etiquettes` |
| `views/conformite.py` | **Conformité** : la carte du module `dossier` (`GET /api/dossier/carte`), affichée telle quelle |
| `views/projet.py` | **Gestion de projet** : PERT (`st.graphviz_chart`), Gantt seul / en équipe (Altair) et Kanban au jour choisi, d'après `GET /api/dossier/projet` |
| `.streamlit/config.toml` | le thème : vert `#2e7d32`, fond crème `#fffaf0`, vert clair `#e8f5e9` |
| `.streamlit/secrets.toml` | les comptes de démo (ignoré par git ; modèle : `secrets.toml.example`) |

## Comptes provisoires et mode dev

Le back n'a pas encore de comptes. En attendant, la connexion est une **illusion côté front** : les comptes
sont lus dans `.streamlit/secrets.toml` (mots de passe stockés en empreinte SHA-256), et la session ne vit que
dans le navigateur. Comptes de démo : `admin` / `admin-nutriscope` (rôle admin) et `utilisateur` / `nutriscope`.

Un **admin** voit en bas de chaque page le bouton « 🛠 Mode dev » : module qui a répondu, latence, autres
produits trouvés, substituts non affichés, outils appelés par l'assistant, JSON brut.

**Limite assumée :** cette connexion ne protège que l'affichage. Tout ce que montre le mode dev, le routeur le
donne à n'importe qui. Le jour où un module « comptes » existe au back, seul `comptes.py` change.

Le dossier s'appelle `views/` et pas `pages/` : `pages/` est réservé par Streamlit (ancienne navigation automatique).

## Le menu n'est jamais écrit en dur

| Section | D'où elle vient |
|---|---|
| NutriScope | les trois pages ci-dessus, l'assistant en premier |
| À venir | `GET /api/modules` → chaque route `planned` d'un module devient une page |
| Labo : comment ça marche | seulement si `GET /api/health` dit `"labo": "ok"` ; une page par chapitre de `GET /api/labo/chapitres` |
| Dossier du projet | seulement si `GET /api/health` dit `"dossier": "ok"` : Conformité, puis Gestion de projet |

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
