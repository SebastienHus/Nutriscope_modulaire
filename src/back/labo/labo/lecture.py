"""
Lire ce que les notebooks ont déjà produit, et le rendre sous UNE forme, quelle que soit la source.

Le labo n'exécute rien : ni notebook, ni modèle, ni LLM. Il lit des fichiers listés dans
catalogue.toml (JSON de synthèse, .md, PNG), relatifs à LABO_RACINE (la racine du dépôt par défaut,
/data sous Docker).

On s'adapte aux sources :
- format du scanner (objectif, choix, mesures, attention) : lu tel quel, `mesures` donne les chiffres clés ;
- JSON libre (RAG, metadata.json) : le catalogue dit quelles clés sont les chiffres clés ;
- pas de JSON (notebooks collectifs) : le texte .md et les figures du chapitre.

Aucun chiffre n'est écrit dans le catalogue : il vient toujours d'un fichier produit par un notebook.
Champ absent = null ou [], jamais une clé qui manque : le front n'a aucun cas particulier.
"""

import json
import os
import tomllib
from pathlib import Path

LABO_DIR = Path(__file__).resolve().parents[1]  # src/back/labo
CATALOGUE = LABO_DIR / "catalogue.toml"
RACINE = Path(os.getenv("LABO_RACINE", LABO_DIR.parents[2]))  # la racine du dépôt


class Introuvable(Exception):
    """Chapitre, étape ou figure absents du catalogue."""


class Labo:
    def __init__(self, catalogue: Path = CATALOGUE, racine: Path = RACINE):
        self.racine = Path(racine)
        self._chapitres = tomllib.loads(Path(catalogue).read_text(encoding="utf-8"))["chapitre"]
        for chapitre in self._chapitres:
            # Un chapitre sans étape (texte et figures seulement) en a une, implicite : une seule page à écrire.
            chapitre.setdefault("etape", [{"id": "synthese", "titre": chapitre["titre"]}])

    def chapitres(self) -> list[dict]:
        """La liste pour le menu."""
        return [{
            "id": c["id"], "titre": c["titre"], "tp": c.get("tp"), "origine": c.get("origine"),
            "question": c.get("question"),
            "etapes": [{"id": e["id"], "titre": self._titre(e), "disponible": self._disponible(c, e)}
                       for e in c["etape"]],
        } for c in self._chapitres]

    def etape(self, chapitre_id: str, etape_id: str) -> dict:
        """La synthèse normalisée d'une étape (disponible: false si son notebook n'a jamais écrit son fichier)."""
        chapitre = self._chapitre(chapitre_id)
        etape = next((e for e in chapitre["etape"] if e["id"] == etape_id), None)
        if etape is None:
            raise Introuvable(f"Étape inconnue : {chapitre_id}/{etape_id}")
        brut = self._json(etape.get("synthese"))
        source = brut or {}
        declares = etape.get("chiffres_cles")
        if declares is not None:
            chiffres = [{"nom": d["nom"], "valeur": _valeur(source, d["cle"]), "format": d.get("format"),
                         "aide": d.get("aide")} for d in declares]
        else:  # format du scanner : les mesures sont les chiffres clés
            chiffres = [{"nom": nom, "valeur": valeur, "format": None, "aide": None}
                        for nom, valeur in source.get("mesures", {}).items()]
        texte = etape.get("texte") or chapitre.get("texte")
        return {
            "chapitre": chapitre["id"], "etape": etape["id"], "tp": chapitre.get("tp"),
            "origine": chapitre.get("origine"), "titre": self._titre(etape),
            "notebook": etape.get("notebook") or chapitre.get("notebook"),
            "disponible": self._disponible(chapitre, etape),
            "objectif": source.get("objectif") if isinstance(source.get("objectif"), str) else None,
            "chiffres_cles": chiffres,
            "tableaux": [{"nom": t["nom"], "lignes": _valeur(source, t["cle"])} for t in etape.get("tableaux", [])],
            "choix": source.get("choix", []),
            "attention": source.get("attention", []),
            "texte_md": self._texte(texte),
            "figures": [{"n": n, "titre": f["titre"]} for n, f in enumerate(chapitre.get("figures", []))],
            "brut": brut,
        }

    def figure(self, chapitre_id: str, n: int) -> Path:
        """Le PNG numéro n du chapitre. Le nom de fichier ne vient jamais de l'URL : pas de chemin piégé possible."""
        figures = self._chapitre(chapitre_id).get("figures", [])
        if not 0 <= n < len(figures):
            raise Introuvable(f"Pas de figure {n} dans {chapitre_id}")
        chemin = self.racine / figures[n]["fichier"]
        if not chemin.is_file():
            raise Introuvable(f"Figure absente du disque : {figures[n]['fichier']}")
        return chemin

    def _chapitre(self, chapitre_id: str) -> dict:
        chapitre = next((c for c in self._chapitres if c["id"] == chapitre_id), None)
        if chapitre is None:
            raise Introuvable(f"Chapitre inconnu : {chapitre_id}")
        return chapitre

    def _titre(self, etape: dict) -> str:
        source = self._json(etape.get("synthese")) or {}
        return etape.get("titre") or source.get("titre") or source.get("etape") or etape["id"]

    def _disponible(self, chapitre: dict, etape: dict) -> bool:
        if etape.get("synthese"):
            return (self.racine / etape["synthese"]).is_file()
        fichiers = [chapitre.get("texte")] + [f["fichier"] for f in chapitre.get("figures", [])]
        return any(f and (self.racine / f).is_file() for f in fichiers)

    def _json(self, relatif: str | None) -> dict | None:
        if not relatif or not (self.racine / relatif).is_file():
            return None
        return json.loads((self.racine / relatif).read_text(encoding="utf-8"))

    def _texte(self, relatif: str | None) -> str | None:
        if not relatif or not (self.racine / relatif).is_file():
            return None
        return (self.racine / relatif).read_text(encoding="utf-8")


def _valeur(source: dict, cle: str):
    """'par_forme.code-barres.hit_rate' → la valeur imbriquée, ou None si un maillon manque."""
    valeur = source
    for morceau in cle.split("."):
        if not isinstance(valeur, dict) or morceau not in valeur:
            return None
        valeur = valeur[morceau]
    return valeur
