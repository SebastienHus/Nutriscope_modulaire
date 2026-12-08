+++
id = "MES-005"
titre = "Les sorties du pipeline portent la licence ODbL"
regle = "odbl"
etat = "en_place"
statut = "brouillon"
valide_par = "sébastien"
valide_le = 2026-12-08
preuves = [
  { type = "test", ref = "tests/test_pipeline.py::test_load_keeps_barcodes_as_text_and_fingerprints_source", montre = "le manifeste du chargement déclare la licence ODbL" },
  { type = "code", ref = "nutriscope/pipeline.py", montre = "l'écriture du manifeste" },
]
+++

## Le risque

Les fichiers produits par le pipeline circulent (Parquet, exports) : sans la licence, on perd
l'obligation de crédit en chemin.

## Ce qu'on a mis en place

Chaque chargement écrit un manifeste qui déclare la source et sa licence ODbL.
