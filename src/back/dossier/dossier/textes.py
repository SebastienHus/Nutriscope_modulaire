"""
Les textes officiels (RGPD, AI Act) : importés une fois depuis l'Office des publications de l'UE,
découpés par article, paragraphe et point, puis relus par le dossier sans réseau.

    python -m dossier.textes importer           # télécharge et réécrit sources/officiel/*.json
    python -m dossier.textes importer --depuis DOSSIER   # depuis des .xhtml déjà téléchargés

Pourquoi l'Office des publications (Cellar) et pas EUR-Lex : EUR-Lex répond aux programmes par une
page de vérification anti-robots ; Cellar sert le même texte, au format XHTML du Journal officiel.

Ce qui est écrit ici est GÉNÉRÉ : on ne le modifie pas à la main. L'explication en langage courant
vit à côté, dans sources/clair/<texte>/art-NNN.md, écrite et relue par nous.

Identifiants d'un passage : "<texte>:<article>.<paragraphe>.<point>", par exemple
"rgpd:9.2.a" (RGPD, article 9, paragraphe 2, point a). Un article sans paragraphe numéroté
a ses points directement sous l'article : "rgpd:4.1" (article 4, définition 1).

Réutilisation : les textes du Journal officiel sont réutilisables en citant la source
(décision 2011/833/UE de la Commission). La source et la date de récupération sont dans chaque JSON.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import date
from pathlib import Path

from .chemins import OFFICIEL

CELLAR = "https://publications.europa.eu/resource/celex/{celex}"

TEXTES = {
    "rgpd": {
        "nom": "RGPD",
        "celex": "32016R0679",
        "titre": "Règlement (UE) 2016/679 relatif à la protection des personnes physiques à l'égard du "
                 "traitement des données à caractère personnel (règlement général sur la protection des données)",
        "cite": "Règlement (UE) 2016/679",
        "lien": "https://eur-lex.europa.eu/eli/reg/2016/679/oj",
    },
    "aiact": {
        "nom": "AI Act",
        "celex": "32024R1689",
        "titre": "Règlement (UE) 2024/1689 établissant des règles harmonisées concernant l'intelligence "
                 "artificielle (règlement sur l'intelligence artificielle)",
        "cite": "Règlement (UE) 2024/1689",
        "lien": "https://eur-lex.europa.eu/eli/reg/2024/1689/oj",
    },
}

ID_PARAGRAPHE = re.compile(r"^\d{3}\.(\d{3})$")
NUMERO_EN_TETE = re.compile(r"^(\d+)\.\s+")


def _propre(texte: str) -> str:
    """Espaces insécables et blancs multiples ramenés à une espace."""
    return re.sub(r"\s+", " ", texte.replace(" ", " ")).strip()


def _texte(element) -> str:
    return _propre(element.get_text(" ", strip=True))


def _sans_notes(element) -> None:
    """Retire les appels de note de bas de page (« (1) » en exposant) : ils ne font pas partie du texte."""
    for note in element.select(".oj-note-tag"):
        note.decompose()


def _points(conteneur, prefixe: str) -> list[dict]:
    """Les points a), b)… d'un paragraphe : chacun est un tableau à deux cellules (étiquette, texte)."""
    points = []
    for table in conteneur.find_all("table", recursive=False):
        cellules = table.find("tr").find_all("td", recursive=False)
        if len(cellules) < 2:
            continue
        etiquette = _texte(cellules[0]).rstrip(")").strip("()")
        points.append({"id": f"{prefixe}.{etiquette}", "etiquette": _texte(cellules[0]), "texte": _texte(cellules[1])})
    return points


def _paragraphe(conteneur, article: str, numero: str | None) -> dict:
    """Un paragraphe : son texte d'introduction et ses points."""
    intro = " ".join(_texte(p) for p in conteneur.find_all("p", class_="oj-normal", recursive=False))
    intro = NUMERO_EN_TETE.sub("", intro) if numero else intro
    prefixe = f"{article}.{numero}" if numero else article
    return {"id": prefixe, "numero": numero, "texte": intro, "points": _points(conteneur, prefixe)}


def decouper_article(div) -> dict:
    """Un <div id="art_N"> du Journal officiel → {numero, titre, paragraphes}."""
    _sans_notes(div)
    numero = div["id"].removeprefix("art_")
    titre = div.find(class_="oj-sti-art")
    paragraphes = []
    libre = []  # contenu placé directement sous l'article, sans paragraphe numéroté
    for enfant in div.find_all(recursive=False):
        identifiant = enfant.get("id", "")
        if enfant.name == "div" and (m := ID_PARAGRAPHE.match(identifiant)):
            paragraphes.append(_paragraphe(enfant, numero, str(int(m.group(1)))))
        elif enfant.name in ("p", "table") and "oj-ti-art" not in (enfant.get("class") or []):
            libre.append(enfant)
    if libre and not paragraphes:
        # Article d'un seul tenant (ex. RGPD art. 4 : une phrase puis des définitions numérotées)
        from bs4 import BeautifulSoup
        enveloppe = BeautifulSoup("<div></div>", "html.parser").div
        for element in libre:
            enveloppe.append(element)
        paragraphes.append(_paragraphe(enveloppe, numero, None))
    return {"numero": numero, "titre": _texte(titre) if titre else "", "paragraphes": paragraphes}


def decouper(xhtml: str, cle: str) -> dict:
    """Le document complet → articles, considérants et annexes, prêts à écrire en JSON."""
    from bs4 import BeautifulSoup

    soupe = BeautifulSoup(xhtml, "html.parser")
    articles = {}
    for div in soupe.find_all("div", id=re.compile(r"^art_\d+$")):
        article = decouper_article(div)
        articles[article["numero"]] = article
    considerants = {}
    for div in soupe.find_all("div", id=re.compile(r"^rct_\d+$")):
        _sans_notes(div)
        considerants[div["id"].removeprefix("rct_")] = re.sub(r"^\(\d+\)\s*", "", _texte(div))
    annexes = {}
    for div in soupe.find_all("div", id=re.compile(r"^anx_[IVXLC]+$")):
        _sans_notes(div)
        annexes[div["id"].removeprefix("anx_")] = _texte(div)
    meta = TEXTES[cle]
    return {
        "cle": cle, "nom": meta["nom"], "celex": meta["celex"], "titre": meta["titre"], "cite": meta["cite"],
        "lien": meta["lien"], "source": CELLAR.format(celex=meta["celex"]),
        "version": "texte publié au Journal officiel (non consolidé)",
        "recupere_le": date.today().isoformat(),
        "articles": articles, "considerants": considerants, "annexes": annexes,
    }


def telecharger(celex: str) -> str:
    import httpx

    r = httpx.get(CELLAR.format(celex=celex), follow_redirects=True, timeout=120,
                  headers={"Accept": "application/xhtml+xml", "Accept-Language": "fra"})
    r.raise_for_status()
    return r.text


def importer(depuis: Path | None = None, destination: Path = OFFICIEL) -> list[Path]:
    destination.mkdir(parents=True, exist_ok=True)
    ecrits = []
    for cle, meta in TEXTES.items():
        xhtml = (depuis / f"{meta['celex']}.xhtml").read_text(encoding="utf-8") if depuis else telecharger(meta["celex"])
        document = decouper(xhtml, cle)
        chemin = destination / f"{cle}.json"
        chemin.write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"{meta['nom']:<7} {len(document['articles'])} articles, {len(document['considerants'])} considérants, "
              f"{len(document['annexes'])} annexes : {chemin}")
        ecrits.append(chemin)
    return ecrits


# --- Lecture -------------------------------------------------------------------------------

_CACHE: dict[Path, dict] = {}


def charger(cle: str, dossier: Path = OFFICIEL) -> dict:
    chemin = dossier / f"{cle}.json"
    if chemin not in _CACHE:
        _CACHE[chemin] = json.loads(chemin.read_text(encoding="utf-8"))
    return _CACHE[chemin]


def passage(reference: str, dossier: Path = OFFICIEL) -> dict:
    """ "rgpd:9.2.a" → {texte, article, titre de l'article, texte du passage}. KeyError s'il n'existe pas."""
    cle, _, chemin = reference.partition(":")
    document = charger(cle, dossier)
    numero = chemin.split(".")[0]
    article = document["articles"][numero]
    for paragraphe in article["paragraphes"]:
        if paragraphe["id"] == chemin:
            return {"reference": reference, "article": numero, "titre": article["titre"], "texte": paragraphe["texte"]}
        for point in paragraphe["points"]:
            if point["id"] == chemin:
                return {"reference": reference, "article": numero, "titre": article["titre"], "texte": point["texte"]}
    if chemin == numero:
        return {"reference": reference, "article": numero, "titre": article["titre"], "texte": ""}
    raise KeyError(reference)


def main() -> None:
    parser = argparse.ArgumentParser(description="Importer les textes officiels (RGPD, AI Act)")
    sous = parser.add_subparsers(dest="commande", required=True)
    imp = sous.add_parser("importer", help="télécharger et découper les textes")
    imp.add_argument("--depuis", type=Path, help="dossier contenant <CELEX>.xhtml déjà téléchargés")
    arguments = parser.parse_args()
    if arguments.commande == "importer":
        importer(arguments.depuis)


if __name__ == "__main__":
    main()
