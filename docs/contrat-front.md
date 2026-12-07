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
| `GET /api/modules` | chaque module : `kind`, `origine`, `tp`, `summary`, `state` |
| `GET /api/health` | `{"status": "ok" \| "degraded", "modules": {nom: "ok" \| "down"}}` : les processus répondent |
| `GET /ready` | même forme, 503 si un service n'est pas prêt (base, index…) |
| `GET /docs` | le Swagger rassemblé de tous les modules |

## Routes des modules : `/api/<module>/<route du module>`

Le routeur ne réécrit pas les routes : le chemin après `/api/<module>` est celui du module.

| Besoin | Requête | Module |
|---|---|---|
| Liste paginée | `GET /api/produits/api/v1/products?limit=20&offset=0&nutriscore=A&rayon=...` | produits (collectif) |
| Fiche produit | `GET /api/produits/api/v1/products/{code}` | produits |
| Nutri-Score expliqué | `GET /api/produits/api/v1/products/{code}/score` | produits |
| Substituts | `GET /api/produits/api/v1/products/{code}/substitutes?n=3` | produits |
| Assistant de l'équipe | `POST /api/produits/api/v1/assistant` `{"question", "historique": []}` | produits |
| Mon assistant | `POST /api/chat/api/chat` `{"question"}` → `{"reponse", "outils"}` | chat (perso) |
| Recherche dans les fiches | `GET /api/rag/recherche?q=...&k=5&rayon=...` | rag |
| Réponse sourcée | `POST /api/rag/reponse` `{"question", "k"}` | rag |
| Lire une étiquette | `POST /api/scanner/etiquettes`, fichier en multipart, champ `image` | scanner (perso) |

La forme exacte de chaque réponse est dans le Swagger (`/docs`), et la liste à jour dans `docs/routes.md`.
Les routes de l'assistant, du RAG et du scanner prennent **plusieurs secondes** (modèle de langage) :
afficher un `st.spinner`, et un délai client d'au moins 120 s.

## Erreurs : une seule forme, quel que soit le module

```json
{"detail": "Base de données indisponible", "code": "unavailable", "module": "produits"}
```

- Le statut HTTP est celui du module : 404 reste 404, 422 reste 422.
- `code` vaut `bad_request`, `not_found`, `validation_error`, `internal_error`, `unavailable` (503), `timeout` (504)…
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
