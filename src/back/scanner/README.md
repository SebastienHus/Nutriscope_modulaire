# Scanner d'étiquettes NutriScope

En magasin, l'utilisateur photographie un produit. Le scanner lit l'étiquette avec un
**modèle de vision**, vérifie ce qu'il a lu, retrouve le produit dans le catalogue et
rend un résultat de forme fixe. Il ne doit jamais inventer un chiffre.

C'est un **workflow** : notre code enchaîne les étapes et choisit le chemin. Le modèle de
vision ne fait que lire la photo.

Atelier du 12/11/2026, entre le TP 18 (architecture de l'assistant) et le TP 19 (RAG).
Le scanner sert ensuite l'assistant gelé au jalon J5 (TP 22), l'API (TP 23) et
l'application de démonstration (TP 24).

## Pourquoi un module à part

Tout le scanner vit dans ce dossier `scanner/` : son code, ses tests, les outils et les
données de l'atelier, ses mesures. C'est un **écart assumé** avec l'atelier, qui demande
`outils/`, `data/` et `docs/mesures_scanner.md` à la racine du dépôt.

- **Autonome** : le module n'importe jamais `nutriscope`. On le développe, le teste et le
  mesure seul.
- **Branchable** : NutriScope l'installe (`pip install -e scanner`) et l'appelle. Le
  scanner reçoit la fonction de recherche dans le catalogue en paramètre ; il ne sait pas
  d'où elle vient.
- **Retirable** : sans ce dossier, NutriScope marche comme avant.

## Organisation

```
scanner/
├── pyproject.toml           le module s'installe seul
├── src/
│   ├── scanner.py           pont pour les outils de mesure (rien d'autre)
│   └── scanner_etiquettes/  le code, un fichier par idée (voir __init__.py)
├── outils/   data/          copiés tels quels depuis l'atelier — NE PAS MODIFIER
├── tests/                   nos tests (avec un faux client de vision, nommé comme tel)
├── essais/                  scripts d'essai à la main (palier 0)
├── notebooks/               un notebook par étape + l'agrégateur (voir plus bas)
├── resultats/               écrit par le script de mesure
└── docs/                    mesures_scanner.md, journal.md
```

## Les notebooks : refaire le chemin et justifier les choix

Chaque palier a son notebook, qui rejoue l'étape en petites cellules, montre les preuves
(mesures réelles) et écrit sa fiche dans `notebooks/syntheses/<etape>.json`.

| Notebook | Rôle |
|---|---|
| `00_agregateur.ipynb` | **point d'entrée** : lance les notebooks d'étape, relit leurs fiches et assemble le dossier de synthèse (choix, preuves, coût, points d'attention) |
| `01_palier0_premier_contact.ipynb` | une photo lue à la main ; froid / chaud ; la taille de l'image change-t-elle les tokens ? |
| `02_palier1_lire.ipynb` | chaque fichier du module, un par un ; tests du contrat ; mesure de référence |

Par défaut, les notebooks **relisent** les mesures officielles (`resultats/<version>.csv`)
au lieu de relancer les 22 photos : chaque passage du script de mesure ajoute une ligne à
`historique.csv`. Pour tout rejouer : `RELANCER_LES_MESURES = True` dans l'agrégateur.

Il faut que le modèle de vision tourne (Ollama) : les notebooks font de vrais appels.

## Installation

Depuis la racine du dépôt NutriScope, venv activé :

```bash
python -m pip install -e scanner
```

Le modèle de vision (Ollama 0.12.7 ou plus récent) :

```bash
ollama pull qwen3-vl:8b-instruct     # bien écrire -instruct
```

## Lancer les outils de l'atelier

**Toujours depuis le dossier `scanner/`** : les outils cherchent `src/scanner.py` et
écrivent `resultats/` à partir du dossier courant.

```bash
cd scanner
pytest outils                                          # le résultat a-t-il la bonne forme ?
python outils/mesurer_scanner.py --version palier1     # lit-il juste ? (22 photos)
python outils/mesurer_scanner.py --version essai --ids 02 10 21   # 3 photos, pour aller vite
python outils/mesurer_scanner.py --historique          # comparer les versions
```

## Le contrat

`scanner_etiquette(image)` reçoit un chemin ou les octets d'une image, et rend :

```
{
  "statut": "verifie" | "non_verifie" | "illisible",
  "produit": {"nom", "marque", "code_barres"},            texte ou null
  "base": "100 g" | "100 ml" | null,
  "nutriments": {"kj", "kcal", "lipides", "satures", "glucides",
                 "sucres", "fibres", "proteines", "sel"},  nombre ou null
  "inferieur_a": [clés lues avec « < »],
  "ingredients": [texte, ...] | null,
  "fiche_catalogue": fiche | null,
  "ecarts": [{"champ", "etiquette", "catalogue"}, ...],
  "alertes": [texte, ...],
  "mesures": {"appels_modele", "latence_s", "tokens_entree", "tokens_sortie"}
}
```

Les règles qui comptent le plus :

- une valeur absente ou illisible vaut `null`, **jamais 0** ;
- on recopie la colonne pour 100 g ou 100 ml, pas celle « par portion » ;
- « < 0,5 g » s'écrit `0.5`, et la clé va dans `inferieur_a` ;
- le scanner ne lève **jamais** d'exception : il rend toujours un résultat conforme,
  avec ses alertes.

## Avancement

| Palier | Contenu | État |
|---|---|---|
| 0 | Premier appel au modèle de vision | fait : 9/9 sur la photo 10, 5,3 s, 1 058 tokens |
| 1 | `scanner_etiquette` : lire, extraire le JSON, rendre le contrat | fait : 99 % justes, 0 inventée, 95 tests passés |
| 2 | Valider la lecture, relancer si elle est fausse | à faire |
| 3 | Aiguiller vers le catalogue (code-barres, puis nom) | à faire |
| 4 | Plusieurs lectures et vote | à faire |
| 5 | Rédacteur et relecteur | à faire |
| 6 | Brancher sur l'assistant NutriScope | à faire |

## Crédits

Photos et fiches : **Open Food Facts**. Base sous licence ODbL, photos sous licence
CC-BY-SA 3.0 ; les auteurs de chaque photo sont dans `data/sources_photos.csv`.
