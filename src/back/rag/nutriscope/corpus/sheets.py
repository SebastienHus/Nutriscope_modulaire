"""
Fiches produits du corpus du RAG (TP du 16/11, bloc 3 ; refondues par l'ADR 0009).

**La fiche ne porte que du texte** : nom, dénomination (``generic_name``), marques, labels, rayon et
code-barres (un identifiant, pas une valeur : il permet de citer le produit). Pas de date d'export.
Aucune valeur chiffrée (nutriments, Nutri-Score, NOVA) ni liste d'ingrédients : elles vivent dans la
base PostgreSQL, lue par les outils de l'assistant (``nutriscope.hybrid.HybridCatalog``). Le RAG sert
à reconnaître un produit ou un type de produit dans une question, la base à donner ses valeurs.

Lit le catalogue nettoyé (par défaut le dernier ``products_clean_<date>.parquet`` du pipeline, les
mêmes produits que la base PostgreSQL ; un CSV nettoyé est aussi accepté) et écrit :

- ``data/sheets/<code>.txt`` : une fiche par produit ;
- ``data/sheets/metadata.jsonl`` : une ligne JSON par produit, pour retrouver les produits par leurs
  mots et citer la source : ``code``, ``name``, ``generic_name``, ``brand`` (la première),
  ``brands``, ``labels``, ``section``, ``pnns_group_1``, ``pnns_group_2``, ``source``. Une valeur
  absente est ``null`` (Chroma ne la stocke pas).

Marques et labels sont rendus lisibles par ``nutriscope.catalog.readable_brands`` et
``readable_labels`` (tags ``xx:trader-joe-s``, ``en:organic`` -> « trader joe s », « bio »), les
mêmes fonctions que pour la fiche de ``chercher_produit``. Une ligne sans valeur (dénomination,
marques, labels) est omise : répétée à l'identique sur des milliers de fiches, « non renseigné »
rapprocherait les fiches entre elles sans aider à les distinguer.

Utilisation ::

    python -m nutriscope.corpus.sheets                     # aussi : python -m nutriscope.pipeline sheets
    python -m nutriscope.corpus.sheets --source data/clean/echantillon_france.csv
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import pandas as pd

from ..catalog import readable_brands, readable_labels
from ..options import DATA_PATH

# Nettoyé du pipeline pour l'échantillon partagé : data/echantillon_france/clean/products_clean_<date>.parquet
PIPELINE_CLEAN_DIR = DATA_PATH / "echantillon_france" / "clean"
DEFAULT_OUTPUT = DATA_PATH / "sheets"
METADATA_FILE = "metadata.jsonl"
UNKNOWN = "non renseigné"
SOURCE_LABEL = "Open Food Facts (licence ODbL)"

# Colonnes obligatoires du nettoyé, puis colonnes lues si elles existent (l'échantillon n'a ni
# generic_name ni brands_tags).
COLUMNS = ["code", "product_name", "pnns_groups_1", "pnns_groups_2"]
EXTRA_COLUMNS = ["generic_name", "brands", "brands_tags", "labels_tags"]

# Valeurs d'Open Food Facts qui signifient « pas de valeur ».
EMPTY_MARKERS = {"", "unknown", "nan", "none", "not-applicable", "not-applicable-category"}


def is_missing(value) -> bool:
    """Vrai pour NaN, None, une chaîne vide et les valeurs OFF comme « unknown »."""
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return str(value).strip().lower() in EMPTY_MARKERS


def text_or_unknown(value) -> str:
    return UNKNOWN if is_missing(value) else str(value).strip()


def text_or_none(value) -> str | None:
    return None if is_missing(value) else str(value).strip()


def brands_of(row: pd.Series) -> list[str]:
    """Marques lisibles : le texte de ``brands`` s'il existe, sinon les tags ``brands_tags``."""
    for column in ("brands", "brands_tags"):
        if not is_missing(row.get(column)):
            return readable_brands(str(row[column]))
    return []


def labels_of(row: pd.Series) -> list[str]:
    value = row.get("labels_tags")
    return [] if is_missing(value) else readable_labels(str(value))


def section_of(row: pd.Series) -> str:
    """Rayon : groupe PNNS 2 (le plus fin), sinon groupe 1."""
    for column in ("pnns_groups_2", "pnns_groups_1"):
        if not is_missing(row.get(column)):
            return str(row[column]).strip()
    return UNKNOWN


def product_to_sheet(row: pd.Series) -> str:
    """Transforme une ligne du catalogue en texte de fiche (texte seulement, ADR 0009)."""
    lines = [f"Produit : {text_or_unknown(row.get('product_name'))}"]
    generic = text_or_none(row.get("generic_name"))
    if generic:
        lines.append(f"Dénomination : {generic}")
    brands = brands_of(row)
    if brands:
        lines.append(f"Marques : {', '.join(brands)}")
    labels = labels_of(row)
    if labels:
        lines.append(f"Labels : {', '.join(labels)}")
    lines.append(f"Rayon : {section_of(row)}")
    lines.append(f"Code-barres : {str(row['code']).strip()}")
    lines.append(f"Source : {SOURCE_LABEL}")
    return "\n".join(lines) + "\n"


def product_metadata(row: pd.Series) -> dict:
    """Une ligne de metadata.jsonl : ce dont le RAG a besoin pour retrouver un produit par ses mots et le citer."""
    brands = brands_of(row)
    labels = labels_of(row)
    return {
        "code": str(row["code"]).strip(),
        "name": text_or_unknown(row.get("product_name")),
        "generic_name": text_or_none(row.get("generic_name")),
        "brand": brands[0] if brands else UNKNOWN,
        "brands": ", ".join(brands) or None,
        "labels": ", ".join(labels) or None,
        "section": section_of(row),
        "pnns_group_1": text_or_none(row.get("pnns_groups_1")),
        "pnns_group_2": text_or_none(row.get("pnns_groups_2")),
        "source": SOURCE_LABEL,
    }


def latest_pipeline_clean(directory: Path = PIPELINE_CLEAN_DIR) -> Path | None:
    """Le nettoyé le plus récent du pipeline, ou None."""
    files = sorted(directory.glob("products_clean_*.parquet")) if directory.is_dir() else []
    return files[-1] if files else None


def read_catalogue(source: Path) -> pd.DataFrame:
    """Colonnes utiles du nettoyé (Parquet du pipeline ou CSV) ; codes-barres gardés en texte (zéros en tête)."""
    source = Path(source)
    if source.suffix == ".parquet":
        df = pd.read_parquet(source)
    else:
        df = pd.read_csv(source, dtype={"code": str}, encoding="utf-8", low_memory=False)
    missing = [column for column in COLUMNS if column not in df.columns]
    if missing:
        raise ValueError(f"{source.name}: missing column(s) {', '.join(missing)}")
    df = df[COLUMNS + [column for column in EXTRA_COLUMNS if column in df.columns]].copy()
    df["code"] = df["code"].astype("string")
    df = df.dropna(subset=["code"])
    df["code"] = df["code"].str.strip()
    duplicates = df["code"].duplicated()
    if duplicates.any():
        print(f"{duplicates.sum()} duplicate barcode(s) ignored (first row kept)")
        df = df[~duplicates]
    return df.reset_index(drop=True)


def write_sheets(df: pd.DataFrame, output_dir: Path, clean: bool = True) -> int:
    """Écrit un <code>.txt par produit et metadata.jsonl ; renvoie le nombre de fiches."""
    output_dir.mkdir(parents=True, exist_ok=True)
    if clean:  # les fiches des produits sortis du catalogue doivent disparaître (seulement nos fichiers)
        for old in [*output_dir.glob("*.txt"), output_dir / METADATA_FILE]:
            old.unlink(missing_ok=True)

    with open(output_dir / METADATA_FILE, "w", encoding="utf-8") as metadata:
        for _, row in df.iterrows():
            code = str(row["code"]).strip()
            (output_dir / f"{code}.txt").write_text(product_to_sheet(row), encoding="utf-8")
            metadata.write(json.dumps(product_metadata(row), ensure_ascii=False) + "\n")
    return len(df)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Génère une fiche texte par produit pour le corpus du RAG.")
    parser.add_argument("--source", type=Path, default=None,
                        help="catalogue nettoyé, Parquet ou CSV (défaut : dernier nettoyé du pipeline, "
                             "data/echantillon_france/clean/products_clean_<date>.parquet)")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="dossier des fiches")
    parser.add_argument("--limit", type=int, default=None, help="seulement les N premiers produits (essais)")
    parser.add_argument("--keep", action="store_true", help="ne vide pas d'abord le dossier de sortie")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    args.source = args.source or latest_pipeline_clean()
    if args.source is None or not args.source.is_file():
        print(f"Cleaned catalogue not found: {args.source or PIPELINE_CLEAN_DIR} "
              f"(run python -m nutriscope.pipeline clean_data first)")
        return 1
    df = read_catalogue(args.source)
    if args.limit:
        df = df.head(args.limit)
    count = write_sheets(df, args.output, clean=not args.keep)
    print(f"{count} sheets written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
