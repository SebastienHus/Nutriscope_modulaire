# ADR 0009 — Les chiffres dans la base, le texte dans le RAG ; le modèle traduit la question en requête structurée

Date : 01/12/2026 — Statut : **acceptée** — Remplace l'ADR 0005 (`chercher_produit` sur l'index du RAG) —
Suit l'ADR 0004 (index Chroma) et l'ADR 0008 (schéma et migrations Alembic)

## Contexte

Les fiches du RAG portaient toutes les valeurs (nutriments, Nutri-Score, NOVA) dans leurs métadonnées, et `RagIndex` refaisait une ligne de
catalogue à partir d'elles. Trois problèmes en sont sortis :

- **deux copies des chiffres** : la base (lue par l'API) et l'index (lu par l'assistant) devaient être
  régénérés ensemble pour ne pas diverger ; une fiche de l'API et une fiche de l'assistant pouvaient
  donner deux valeurs ;
- **une similarité ne sait pas comparer des valeurs** (« pâte à tartiner moins sucrée » rendait des
  pâtes à tartiner dans le désordre) : filtres et tris étaient refaits en Python sur les métadonnées,
  là où une base sait le faire ;
- **des chiffres dans le texte vectorisé** : toutes les fiches partageaient la même structure de
  valeurs, les scores de similarité étaient serrés (0,54 à 0,67) et peu discriminants.

La comparaison de l'ADR 0005 avait aussi montré que **la base perdait les marques** (`null` pour 169
produits sur 200) : l'échantillon n'a pas de colonne `brands_tags`, seule lue par `load_database`.

## Décision

**Répartition des rôles :**

| Où | Ce qui y vit |
|---|---|
| **PostgreSQL** (source de vérité) | nutriments, Nutri-Score (lettre et score), NOVA, éco-score, ingrédients, et aussi nom, dénomination, marques, labels |
| **RAG, collection `sheets`** | du texte seulement : nom, dénomination (`generic_name`), marques, labels lisibles, rayon, code-barres (identifiant pour citer le produit). Ni chiffre, ni ingrédients, ni date d'export |
| **RAG, collection `documents`** | inchangée |
| **Modèle** | traduit la question en arguments d'outils (mots-clés, `nutriscore_max`, `tri`, seuils `max` / `min`) |

Le RAG traduit du texte en codes-barres, la base rend les lignes, filtre et classe :

```text
question ──► modèle (arguments) ──► RagIndex : texte -> codes ──► SqlCatalog : lignes, filtre, seuils, tri ──► build_fiche
```

- **`HybridCatalog`** (`nutriscope/hybrid.py`) remplace `RagIndex` comme catalogue de l'assistant et du
  scanner (`catalog.default_catalog`). Il garde l'interface `find_by_code` / `search_by_name` : le
  contrat de `chercher_produit` (TP 18) et le scanner ne changent pas.
  - code-barres : lecture directe dans la base ;
  - nom : `RagIndex.search_codes` (mots du nom, de la dénomination ou de la marque parmi les 20 fiches
    les plus proches, sinon repli sémantique ≥ 0,5 et à moins de 0,03 de la meilleure), puis lignes lues
    dans la base **dans l'ordre du RAG** ;
  - type de produit : `RagIndex.type_codes` (mots sur toutes les fiches, sinon repli sémantique), puis
    `SqlCatalog.rank` : filtre Nutri-Score, seuils, tri (valeur inconnue en dernier).
- **Un code présent dans l'index mais absent de la base est ignoré** : fiches et base viennent du même
  nettoyé ; l'étape `sheets` suit `load_database` dans le pipeline.
- **`lister_produits` gagne des seuils** `max` et `min` (`{"sucres": 5}`, `{"fibres": 6}`, clés des
  nutriments de la fiche, nombres de 0 à 1 000) : « moins de 5 g de sucres » ou « riche en fibres »
  deviennent une condition SQL, plus un repli sémantique bruité. Une valeur inconnue ne passe jamais
  un seuil.
- **`chercher_produit` gagne `details`** (booléen) : la liste d'ingrédients n'est ajoutée que sur
  demande, coupée à 600 caractères (contexte de 4 096 tokens du modèle local). La fiche gagne aussi
  `denomination`. La route `GET /products/{code}` de l'API rend toujours les ingrédients.
- **`generic_name` traverse tout le pipeline** : `options.ini`, nettoyage (espaces normalisés, vide →
  `NULL`), colonne `products.generic_name` (ajoutée à la migration `0001`), fiche du RAG, fiche des
  outils et de l'API. L'échantillon partagé n'a pas cette colonne : elle reste vide sur l'échantillon,
  renseignée sur l'export complet (environ 1 % des produits).
- **Marques et labels lisibles**, avec une seule fonction pour la fiche du RAG et celle des outils
  (`catalog.readable_brands`, `catalog.readable_labels`) : tags Open Food Facts sans préfixe ni tirets
  (`xx:trader-joe-s` → « trader joe s »), labels fréquents en français (`en:organic` → « bio »), pour
  que « biscuits bio » trouve les biscuits bio par les mots. Les labels `en:nutriscore-grade-x` (un
  chiffre déguisé) et les codes de certificateurs (`fr-bio-01`) sont écartés.
- **Marques en base** : sans `brands_tags`, `load_database` construit les tags à partir de `brands`, au
  format d'Open Food Facts (`create_database.brand_tags`). Les produits de l'échantillon retrouvent
  leurs marques dans la base.
- **Ce qui ne change pas** : `chercher_document`, l'aiguillage `closest_collection` et les garde-fous de
  l'agent (question de précision construite en code pour un produit `ambigu`, réponse fixe pour une
  question générale sans passage, repli sur l'outil le plus proche pour une réponse chiffrée sans
  outil, réponse de repli sur une réponse coupée).

## Conséquences

- ➕ **Une seule copie des chiffres** : l'assistant, le scanner et l'API lisent la même base ; l'API
  passe son propre `Engine` à l'assistant.
- ➕ Filtres et tris faits par la base, sur des critères chiffrés que le modèle exprime (`max`, `min`).
- ➕ Fiches plus courtes, centrées sur ce qui distingue un produit d'un autre (nom, dénomination,
  marque, labels).
- ➕ Les marques de l'échantillon sont enfin en base.
- ➖ L'assistant dépend de **trois** services : Chroma, Ollama (vectorisation de la question) et
  PostgreSQL. Sans l'un d'eux, l'outil renvoie `{"erreur": "tool unavailable"}`.
- ➖ L'index et la base doivent porter les mêmes produits : relancer `sheets` puis `embeddings` après
  chaque `load_database` (`make rag`).
- ➖ **Seuils à remesurer** : le texte vectorisé a changé (plus de chiffres, nouvelles lignes), donc
  `NAME_THRESHOLD` (0,5), `NAME_MARGIN` (0,03), `LIST_MARGIN` (0,05) et l'aiguillage
  `closest_collection` doivent être recalibrés sur l'index reconstruit (`python -m nutriscope.rag.index
  --rebuild`), avec les mêmes jeux de mesure que le 18/11/2026 (docs/ia/rag.md).
- ➖ `total` reste plafonné à 20 pour une recherche par nom ; une liste de produits est plafonnée à
  20 000 codes (paramètres d'une requête SQL), au-dessus de la taille de l'échantillon (5 316).
- ➖ Les erreurs d'Open Food Facts passent telles quelles (ex. un « Coca Cola Zero » à 335 kcal).

Sources : brief TP 18 (contrat de `chercher_produit`) ; mesures du 18 et du
19/11/2026 (docs/ia/rag.md).
