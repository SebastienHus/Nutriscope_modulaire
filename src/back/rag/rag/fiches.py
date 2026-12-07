"""
Étape 1 du RAG : transformer le catalogue en fiches texte, une par produit.

Pourquoi des fiches texte ? Un modèle d'embeddings ne lit pas un tableau : il lit du texte.
On écrit donc, pour chaque produit, un petit texte qui ressemble à ce qu'un humain lirait
sur une fiche produit (nom, marque, rayon, Nutri-Score, valeurs pour 100 g, ingrédients).

Ce que produit ce module, dans `rag/data/corpus/fiches/` (dossier ignoré par git, on le régénère) :
- un fichier `<code>.txt` par produit : le texte qui sera vectorisé ;
- un fichier `metadonnees.jsonl` : une ligne JSON par produit, avec les six métadonnées
  (code, nom, marque, rayon, nutriscore, source) qui serviront aux filtres de la recherche.

Règle reprise du TP 18 : une valeur inconnue reste inconnue. Dans le texte, on écrit
« non renseigné » ; dans les métadonnées, on écrit null. Jamais 0, jamais une moyenne.

Quels produits ? Le catalogue complet compte près d'un million de produits : trop pour un TP.
On garde les produits vendus en France qui ont un nom, les plus complets d'abord, plus
quelques produits connus utilisés dans les démonstrations.

Usage, à la racine du dépôt :
    python -m rag.fiches                 # 3 000 fiches (valeur par défaut)
    python -m rag.fiches --nombre 500    # moins de fiches, pour aller vite

Données : © Open Food Facts contributors — ODbL.
"""

import argparse
import json
from pathlib import Path

import duckdb

from nutriscope.assistant.catalog import default_catalog_path
from .chemins import DOSSIER_FICHES

NOMBRE_FICHES = 3000
SOURCE = "Open Food Facts"

# Produits utilisés dans la démonstration du TP 18 : on les veut dans le corpus,
# même s'ils ne font pas partie des plus complets.
CODES_DEMO = [
    "3017620422003",  # Nutella
    "5449000000996",  # Coca-Cola
]

# Les rayons d'Open Food Facts (colonne pnns_groups_1) sont en anglais : on les traduit,
# car les questions des utilisateurs seront en français.
RAYONS = {
    "Sugary snacks": "Produits sucrés",
    "Cereals and potatoes": "Féculents",
    "Milk and dairy products": "Produits laitiers",
    "Fish Meat Eggs": "Viandes, poissons, œufs",
    "Beverages": "Boissons",
    "Fat and sauces": "Matières grasses et sauces",
    "Composite foods": "Plats préparés",
    "Fruits and vegetables": "Fruits et légumes",
    "Salty snacks": "Snacks salés",
    "Baby foods": "Alimentation infantile",
    "Alcoholic beverages": "Boissons alcoolisées",
}

# Même chose pour la catégorie plus fine (colonne pnns_groups_2).
CATEGORIES = {
    "Sweets": "Confiseries",
    "Biscuits and cakes": "Biscuits et gâteaux",
    "Cereals": "Céréales",
    "Dressings and sauces": "Sauces et condiments",
    "One-dish meals": "Plats complets",
    "Milk and yogurt": "Laits et yaourts",
    "Cheese": "Fromages",
    "Processed meat": "Charcuterie",
    "Bread": "Pains",
    "Fish and seafood": "Poissons et fruits de mer",
    "Vegetables": "Légumes",
    "Meat": "Viandes",
    "Chocolate products": "Chocolats",
    "Fats": "Matières grasses",
    "Appetizers": "Apéritifs",
    "Sweetened beverages": "Boissons sucrées",
    "Breakfast cereals": "Céréales du petit-déjeuner",
    "Salty and fatty products": "Produits gras et salés",
    "Teas and herbal teas and coffees": "Thés, tisanes et cafés",
    "Fruits": "Fruits",
    "Ice cream": "Glaces",
    "Legumes": "Légumineuses",
    "Nuts": "Fruits à coque",
    "Fruit juices": "Jus de fruits",
    "Dairy desserts": "Desserts lactés",
    "Pastries": "Viennoiseries et pâtisseries",
    "Pizza pies and quiches": "Pizzas, tartes et quiches",
    "Artificially sweetened beverages": "Boissons édulcorées",
    "Dried fruits": "Fruits secs",
    "Plant-based milk substitutes": "Boissons végétales",
    "Potatoes": "Pommes de terre",
    "Sandwiches": "Sandwichs",
    "Eggs": "Œufs",
    "Unsweetened beverages": "Boissons non sucrées",
    "Soups": "Soupes",
    "Waters and flavored waters": "Eaux et eaux aromatisées",
    "Alcoholic beverages": "Boissons alcoolisées",
    "Baby foods": "Alimentation infantile",
    "Fruit nectars": "Nectars de fruits",
    "Offals": "Abats",
    "Baby milks": "Laits infantiles",
}

# Les valeurs nutritionnelles écrites dans la fiche : (libellé lisible, colonne, unité)
NUTRIMENTS = [
    ("énergie", "energy-kcal_100g", "kcal"),
    ("matières grasses", "fat_100g", "g"),
    ("dont acides gras saturés", "saturated-fat_100g", "g"),
    ("glucides", "carbohydrates_100g", "g"),
    ("dont sucres", "sugars_100g", "g"),
    ("fibres", "fiber_100g", "g"),
    ("protéines", "proteins_100g", "g"),
    ("sel", "salt_100g", "g"),
]

LONGUEUR_MAX_INGREDIENTS = 300  # caractères : la fiche doit rester courte

INCONNU = "non renseigné"


# --------------------------------------------------------------------------------------
# 1. Choisir les produits
# --------------------------------------------------------------------------------------

def selectionner_produits(chemin_catalogue: Path, nombre: int) -> list[dict]:
    """
    Les produits qui deviendront des fiches, sous forme de dictionnaires (une clé par colonne).

    On garde :
    - les produits vendus en France (le public de NutriScope) ;
    - qui ont un nom (une fiche sans nom ne peut pas être retrouvée par son nom) ;
    - dont le code-barres ne contient que des chiffres (il sert de nom de fichier) ;
    - les plus complets d'abord, puis par code pour que le tirage soit toujours le même.
    Les produits de CODES_DEMO sont ajoutés en plus, s'ils existent.
    """
    colonnes = [
        "code", "product_name", "brands", "pnns_groups_1", "pnns_groups_2", "quantity",
        "nutriscore_grade", "nova_group", "ingredients_text", "completeness",
    ]
    colonnes += [colonne for _, colonne, _ in NUTRIMENTS]
    liste_colonnes = ", ".join(f'"{colonne}"' for colonne in colonnes)

    requete_meilleurs = f"""
        SELECT {liste_colonnes}
        FROM read_parquet(?)
        WHERE contains(countries_tags, 'en:france')
          AND product_name IS NOT NULL
          AND trim(product_name) <> ''
          AND regexp_matches(code, '^[0-9]+$')
        ORDER BY completeness DESC NULLS LAST, code
        LIMIT ?
    """
    requete_demo = f"""
        SELECT {liste_colonnes}
        FROM read_parquet(?)
        WHERE code IN (SELECT unnest(?))
    """

    connexion = duckdb.connect()  # base en mémoire : rien n'est écrit sur le disque
    try:
        meilleurs = connexion.execute(requete_meilleurs, [str(chemin_catalogue), nombre]).df()
        demo = connexion.execute(requete_demo, [str(chemin_catalogue), CODES_DEMO]).df()
    finally:
        connexion.close()

    # On met les deux listes bout à bout, en évitant les doublons (même code-barres)
    produits = []
    codes_deja_vus = set()
    for tableau in (demo, meilleurs):
        for produit in tableau.to_dict(orient="records"):
            if produit["code"] in codes_deja_vus:
                continue
            codes_deja_vus.add(produit["code"])
            produits.append(produit)
    return produits


# --------------------------------------------------------------------------------------
# 2. Nettoyer une valeur
# --------------------------------------------------------------------------------------

def valeur_connue(valeur) -> bool:
    """Vrai si la valeur est renseignée. None, NaN, "" et "unknown" comptent comme inconnus."""
    if valeur is None:
        return False
    if isinstance(valeur, float) and valeur != valeur:  # NaN est la seule valeur différente d'elle-même
        return False
    if isinstance(valeur, str) and valeur.strip().lower() in ("", "unknown"):
        return False
    return True


def texte_ou_none(valeur) -> str | None:
    """Une valeur texte nettoyée, ou None si elle est inconnue."""
    if not valeur_connue(valeur):
        return None
    return str(valeur).strip()


def premiere_marque(marques) -> str | None:
    """Open Food Facts liste parfois plusieurs marques ("Ferrero, Nutella") : on garde la première."""
    marques = texte_ou_none(marques)
    if marques is None:
        return None
    return marques.split(",")[0].strip()


def nutriscore_ou_none(grade) -> str | None:
    """"a" à "e" deviennent "A" à "E" ; tout le reste ("not-applicable", "unknown"…) devient None."""
    grade = texte_ou_none(grade)
    if grade is None or grade.lower() not in ("a", "b", "c", "d", "e"):
        return None
    return grade.upper()


def nombre_en_texte(valeur, unite: str) -> str:
    """12.5 et "g" donnent "12,5 g" (virgule française) ; une valeur inconnue donne "non renseigné"."""
    if not valeur_connue(valeur):
        return INCONNU
    arrondi = round(float(valeur), 2)
    # 12.0 s'écrit "12", 12.50 s'écrit "12,5" : on enlève les zéros inutiles
    texte = f"{arrondi:.2f}".rstrip("0").rstrip(".")
    return f"{texte.replace('.', ',')} {unite}"


def ingredients_courts(ingredients) -> str:
    """Les ingrédients, coupés à LONGUEUR_MAX_INGREDIENTS caractères sur une fin de mot."""
    ingredients = texte_ou_none(ingredients)
    if ingredients is None:
        return INCONNU
    ingredients = " ".join(ingredients.split())  # retours à la ligne et espaces multiples → un espace
    if len(ingredients) <= LONGUEUR_MAX_INGREDIENTS:
        return ingredients
    coupe = ingredients[:LONGUEUR_MAX_INGREDIENTS]
    coupe = coupe[:coupe.rfind(" ")]  # on ne coupe pas un mot en deux
    return coupe + "…"


# --------------------------------------------------------------------------------------
# 3. Écrire la fiche et ses métadonnées
# --------------------------------------------------------------------------------------

def metadonnees_brutes(produit: dict) -> dict:
    """Les six métadonnées d'un produit, telles qu'écrites dans metadonnees.jsonl (null si inconnue)."""
    rayon_anglais = texte_ou_none(produit.get("pnns_groups_1"))
    return {
        "id": f"fiche:{produit['code']}",
        "code": produit["code"],
        "nom": texte_ou_none(produit.get("product_name")),
        "marque": premiere_marque(produit.get("brands")),
        "rayon": RAYONS.get(rayon_anglais) if rayon_anglais else None,
        "nutriscore": nutriscore_ou_none(produit.get("nutriscore_grade")),
        "source": SOURCE,
    }


def ecrire_texte_fiche(produit: dict) -> str:
    """Le texte d'une fiche : c'est lui que le modèle d'embeddings lira."""
    meta = metadonnees_brutes(produit)
    categorie_anglais = texte_ou_none(produit.get("pnns_groups_2"))
    categorie = CATEGORIES.get(categorie_anglais) if categorie_anglais else None
    nova = produit.get("nova_group")

    lignes = []
    # Première ligne : nom et marque, ce que l'utilisateur tapera le plus souvent
    if meta["marque"]:
        lignes.append(f"Produit : {meta['nom']} — {meta['marque']}")
    else:
        lignes.append(f"Produit : {meta['nom']} — marque {INCONNU}")
    lignes.append(f"Code-barres : {meta['code']}")
    lignes.append(f"Rayon : {meta['rayon'] or INCONNU}")
    lignes.append(f"Catégorie : {categorie or INCONNU}")
    lignes.append(f"Quantité : {texte_ou_none(produit.get('quantity')) or INCONNU}")
    lignes.append(f"Nutri-Score : {meta['nutriscore'] or INCONNU}")
    lignes.append(f"Groupe NOVA : {int(nova) if valeur_connue(nova) else INCONNU}")

    valeurs = []
    for libelle, colonne, unite in NUTRIMENTS:
        valeurs.append(f"{libelle} {nombre_en_texte(produit.get(colonne), unite)}")
    lignes.append("Valeurs pour 100 g : " + ", ".join(valeurs))

    lignes.append(f"Ingrédients : {ingredients_courts(produit.get('ingredients_text'))}")
    lignes.append(f"Source : {SOURCE} (licence ODbL)")
    return "\n".join(lignes) + "\n"


def generer_corpus(dossier: Path = DOSSIER_FICHES, nombre: int = NOMBRE_FICHES,
                   chemin_catalogue: Path | None = None) -> int:
    """
    Écrit les fiches et metadonnees.jsonl dans `dossier`. Rend le nombre de fiches écrites.

    Relancer la génération donne exactement le même corpus : chaque fiche est réécrite, et
    les fiches orphelines (produits d'un lancement précédent, absents de celui-ci) sont
    supprimées. On ne vide pas tout le dossier d'un coup : sous Windows, un antivirus ou
    l'indexeur peut tenir un fichier ouvert un instant, et la suppression échouerait.
    """
    chemin_catalogue = Path(chemin_catalogue) if chemin_catalogue else default_catalog_path()
    produits = selectionner_produits(chemin_catalogue, nombre)

    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)

    # 1. On écrit (ou réécrit) une fiche par produit, et sa ligne de métadonnées
    fichiers_ecrits = set()
    with open(dossier / "metadonnees.jsonl", "w", encoding="utf-8") as fichier_meta:
        for produit in produits:
            nom_fichier = f"{produit['code']}.txt"
            texte = ecrire_texte_fiche(produit)
            (dossier / nom_fichier).write_text(texte, encoding="utf-8")
            fichiers_ecrits.add(nom_fichier)
            ligne_json = json.dumps(metadonnees_brutes(produit), ensure_ascii=False)
            fichier_meta.write(ligne_json + "\n")

    # 2. On supprime les fiches qui ne correspondent plus à aucun produit
    for chemin in dossier.glob("*.txt"):
        if chemin.name not in fichiers_ecrits:
            chemin.unlink()
    return len(produits)


def main() -> None:
    parser = argparse.ArgumentParser(description="Écrit les fiches produits du corpus RAG.")
    parser.add_argument("--nombre", type=int, default=NOMBRE_FICHES, help="nombre de produits les plus complets")
    parser.add_argument("--dossier", default=str(DOSSIER_FICHES))
    args = parser.parse_args()
    total = generer_corpus(Path(args.dossier), args.nombre)
    print(f"{total} fiches écrites dans {args.dossier}")


if __name__ == "__main__":
    main()
