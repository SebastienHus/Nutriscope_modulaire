# Contrat entre le front Streamlit (TP 24) et le back NutriScope

Le front ne parle **qu'au routeur**. Il ne connaît ni les ports ni les adresses des modules.

## Une seule adresse

| Où | `GATEWAY_URL` |
|---|---|
| Développement (routeur lancé à la main) | `http://127.0.0.1:8100` |
| Docker (TP 25) | `http://gateway:8000` |

Lancer le routeur, depuis la racine du dépôt modulaire :

```bash
.venv/Scripts/python -m uvicorn gateway.main:app --port 8100     # Swagger : http://127.0.0.1:8100/docs
```

## Routes du routeur

| Route | Réponse |
|---|---|
| `GET /api/modules` | chaque module : `kind`, `origine`, `tp`, `summary`, `state`, `planned` {route: ce qu'elle fera}, `partial` {route: ce qui manque} |
| `GET /api/health` | `{"status": "ok" \| "degraded", "modules": {nom: "ok" \| "down"}}` : les processus répondent |
| `GET /ready` | même forme, 503 si un service n'est pas prêt (base, index…) |
| `GET /docs` | le Swagger rassemblé de tous les modules |

## Routes des modules : `/api/<module>/<route du module>`

Le routeur ne réécrit pas les routes : le chemin après `/api/<module>` est celui du module.
**L'assistant mis en avant est `chat`** ; celui de l'équipe sera décommissionné.

| Besoin | Requête | Module | État |
|---|---|---|---|
| **Poser une question** | `POST /api/chat/api/chat` `{"question"}` → `{"reponse", "outils"}` | chat (perso) | fait |
| **Chercher un produit** (nom ou code-barres, sans LLM) | `GET /api/chat/api/produits?q=...&limit=10` → `{"total", "produits": [fiches]}` | chat (perso) | fait |
| Lire une étiquette | `POST /api/scanner/etiquettes`, fichier en multipart, champ `image` | scanner (perso) | partiel |
| Recherche dans les fiches | `GET /api/rag/recherche?q=...&k=5&rayon=...` | rag | fait |
| Réponse sourcée | `POST /api/rag/reponse` `{"question", "k"}` | rag | fait |
| Liste paginée | `GET /api/produits/api/v1/products?limit=20&offset=0&nutriscore=A&rayon=...` | produits (collectif) | fait |
| Fiche produit | `GET /api/produits/api/v1/products/{code}` | produits | fait |
| Nutri-Score expliqué | `GET /api/produits/api/v1/products/{code}/score` | produits | partiel |
| Substituts | `GET /api/produits/api/v1/products/{code}/substitutes?n=3` | produits | fait |
| Prédire un Nutri-Score | `POST /api/score/predictions` | score | prévu (501) |
| Le modèle de prédiction | `GET /api/score/modele` | score | prévu (501) |
| Rayon d'une photo | `POST /api/image/predictions` | image | prévu (501) |
| Segments du catalogue | `GET /api/substitution/segments` | substitution | prévu (501) |
| Labo (vitrine des notebooks) | voir plus bas | labo | fait, profil `demo` |
| Cadrage du projet (bloc 1) | voir plus bas | cadrage | fait, profil `demo` |
| Assistant de l'équipe | `POST /api/produits/api/v1/assistant` | produits | à ne plus utiliser |

La colonne « État » est une photo : la vérité est dans `GET /api/modules` (`planned`, `partial`).
La forme exacte de chaque réponse est dans le Swagger (`/docs`), et la liste à jour dans `docs/routes.md`.

## Quel écran afficher : le statut suffit

| Réponse | Écran |
|---|---|
| 501, `code = "not_implemented"` | « Pas encore implémenté » ; `detail` dit ce que fera la route |
| 2xx avec l'en-tête `X-Implementation: partial` | la page, avec un bandeau « Partiellement implémenté » ; ce qui manque : `GET /api/modules` → `<module>.partial[<route>]` |
| autre 4xx / 5xx | écran d'erreur, qui affiche `detail` (503 et 504 : « service momentanément indisponible ») |
| 2xx sans l'en-tête | la page normale |

## Le labo (FICHE_MODULE_LABO.md, section 5)

Présent seulement quand le routeur est lancé avec `GATEWAY_PROFILS=demo` ; sinon absent de
`/api/modules` et de `/api/health` (pas « down »). Le menu Labo s'affiche si `/api/health` dit `"labo": "ok"`.

| Route | Rend |
|---|---|
| `GET /api/labo/chapitres` | `[{id, titre, tp, origine, question, etapes: [{id, titre, disponible}]}]` |
| `GET /api/labo/chapitres/{chapitre}/etapes/{etape}` | `{chapitre, etape, tp, origine, titre, notebook, disponible, objectif, chiffres_cles: [{nom, valeur, format, aide}], tableaux: [{nom, lignes}], choix: [{choix, pourquoi, preuve}], attention: [], texte_md, figures: [{n, titre}], brut}` |
| `GET /api/labo/figures/{chapitre}/{n}` | le PNG (`image/png`) |

`format` d'un chiffre clé : `pourcent` (0,714 → 71,4 %), `decimal`, `entier`, `secondes`, `oui_non`, ou `null`
(alors l'afficher tel quel). Un chapitre sans notebook à étapes a une seule étape, `synthese`.
Chapitres : `scanner`, `rag` (7 étapes), `photo-rayon`, `eda`, `segmentation`, `prediction-nutriscore`.
Les routes de l'assistant, du RAG et du scanner prennent **plusieurs secondes** (modèle de langage) :
afficher un `st.spinner`, et un délai client d'au moins 120 s.

## Le cadrage (src/back/cadrage/README.md)

Même règle que le labo : profil `demo` seulement. Le menu « Cadrage du projet » s'affiche si
`/api/health` dit `"cadrage": "ok"`, avec une page par section du sommaire.

| Route | Rend |
|---|---|
| `GET /api/cadrage/sommaire` | `[{id, titre, icone, competence, tp, resume, documents: [{id, titre, origine, disponible}], fichiers: [{nom, titre, disponible}]}]` |
| `GET /api/cadrage/sections/{section}/documents/{document}` | `{section, document, titre, origine, fichier, blocs: [{type: "texte", md} \| {type: "image", nom, legende}]}` |
| `GET /api/cadrage/images/{nom}` | l'image (PNG ou JPEG) |
| `GET /api/cadrage/fichiers/{nom}` | le fichier à télécharger (tableur, CSV, HTML) |

`origine` d'un document : `collectif` (version finale de l'équipe) ou `perso` (brouillon récupéré).

## Erreurs : une seule forme, quel que soit le module

```json
{"detail": "Base de données indisponible", "code": "unavailable", "module": "produits"}
```

- Le statut HTTP est celui du module : 404 reste 404, 422 reste 422.
- `code` vaut `bad_request`, `not_found`, `validation_error`, `internal_error`, `not_implemented` (501), `unavailable` (503), `timeout` (504)…
- `detail` est une phrase en français, affichable telle quelle.

Un seul gestionnaire suffit côté Streamlit :

```python
def appeler(methode: str, chemin: str, **kwargs):
    try:
        reponse = httpx.request(methode, GATEWAY_URL + chemin, timeout=120, **kwargs)
    except httpx.TransportError:
        st.error("Le serveur NutriScope ne répond pas.")
        return None
    if reponse.status_code >= 400:
        erreur = reponse.json()
        if erreur["code"] in ("unavailable", "timeout"):
            st.warning(f"Service momentanément indisponible ({erreur['module']}) : {erreur['detail']}")
        else:
            st.error(erreur["detail"])
        return None
    return reponse
```

## En-têtes de chaque réponse relayée

- `X-Module` : le module qui a répondu ;
- `X-Process-Time-Ms` : la latence mesurée par le routeur (demandée au TP 23), affichable telle quelle.
