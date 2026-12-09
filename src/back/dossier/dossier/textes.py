"""
Les textes officiels : importés une fois, découpés par article, paragraphe et point, puis relus par
le dossier sans réseau.

    python -m dossier.textes importer                 # télécharge et réécrit sources/officiel/*.json
    python -m dossier.textes importer loi78 rgaa      # seulement ces textes
    python -m dossier.textes importer --depuis DOSSIER   # depuis des fichiers déjà téléchargés

D'où vient chaque texte (son « format ») :
- jo   : RGPD et AI Act, depuis l'Office des publications de l'UE (Cellar). EUR-Lex répond aux
         programmes par une page anti-robots ; Cellar sert le même texte, en XHTML du Journal officiel.
- cnil : la loi Informatique et Libertés, depuis la version consolidée publiée par la CNIL.
         Légifrance, qui fait foi, refuse les programmes : en cas d'écart, c'est Légifrance qui compte.
- rgaa : le RGAA, depuis le fichier des critères publié par la DINUM (dépôt officiel du référentiel).
         Une thématique = un article, un critère = un paragraphe, un test = un point (« rgaa:11.1.2 »).
- lien : les licences. Leur texte n'est pas importé : la page renvoie vers l'original.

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
        "format": "jo",
        "nom": "RGPD",
        "celex": "32016R0679",
        "titre": "Règlement (UE) 2016/679 relatif à la protection des personnes physiques à l'égard du "
                 "traitement des données à caractère personnel (règlement général sur la protection des données)",
        "cite": "Règlement (UE) 2016/679",
        "lien": "https://eur-lex.europa.eu/eli/reg/2016/679/oj",
    },
    "aiact": {
        "format": "jo",
        "nom": "AI Act",
        "celex": "32024R1689",
        "titre": "Règlement (UE) 2024/1689 établissant des règles harmonisées concernant l'intelligence "
                 "artificielle (règlement sur l'intelligence artificielle)",
        "cite": "Règlement (UE) 2024/1689",
        "lien": "https://eur-lex.europa.eu/eli/reg/2024/1689/oj",
    },
    "loi78": {
        "format": "cnil",
        "nom": "Informatique et Libertés",
        "titre": "Loi n° 78-17 du 6 janvier 1978 relative à l'informatique, aux fichiers et aux libertés",
        "cite": "Loi n° 78-17 du 6 janvier 1978",
        "lien": "https://www.legifrance.gouv.fr/loda/id/JORFTEXT000000886460",
        "source": "https://www.cnil.fr/fr/la-loi-informatique-et-libertes",
        "version": "version consolidée publiée par la CNIL (Légifrance fait foi)",
    },
    "rgaa": {
        "format": "rgaa",
        "nom": "RGAA",
        "titre": "Référentiel général d'amélioration de l'accessibilité (RGAA), version 4.1",
        "cite": "RGAA 4.1",
        "lien": "https://accessibilite.numerique.gouv.fr/methode/criteres-et-tests/",
        "source": "https://raw.githubusercontent.com/DISIC/accessibilite.numerique.gouv.fr/main/RGAA/criteres.json",
        "version": "critères et tests publiés par la DINUM",
    },
    "licences": {
        "format": "lien",
        "nom": "Licences",
        "titre": "Licences des données Open Food Facts : ODbL 1.0 (la base) et CC BY-SA 3.0 (les photos)",
        "cite": "ODbL 1.0 · CC BY-SA 3.0",
        "lien": "https://opendatacommons.org/licenses/odbl/1-0/",
        "liens": [["Open Database License (ODbL) 1.0, texte officiel (en anglais)",
                   "https://opendatacommons.org/licenses/odbl/1-0/"],
                  ["Creative Commons BY-SA 3.0, texte juridique (en anglais)",
                   "https://creativecommons.org/licenses/by-sa/3.0/legalcode"],
                  ["Conditions d'utilisation d'Open Food Facts",
                   "https://world.openfoodfacts.org/terms-of-use"]],
        "version": "texte non importé : lien vers l'original",
    },
}
IMPORTES = [cle for cle, meta in TEXTES.items() if meta["format"] != "lien"]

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
    return _document(cle, articles, considerants=considerants, annexes=annexes,
                     source=CELLAR.format(celex=TEXTES[cle]["celex"]),
                     version="texte publié au Journal officiel (non consolidé)")


def _document(cle: str, articles: dict, **autres) -> dict:
    meta = TEXTES[cle]
    return {"cle": cle, "nom": meta["nom"], "celex": meta.get("celex"), "titre": meta["titre"], "cite": meta["cite"],
            "lien": meta["lien"], "source": meta.get("source"), "version": meta.get("version"),
            "recupere_le": date.today().isoformat(), "articles": articles, "considerants": {}, "annexes": {}} | autres


# --- La loi Informatique et Libertés (page de la CNIL) ------------------------------------------

TITRE_ARTICLE = re.compile(r"^Article (\d+(?:-\d+)?)(?:\s*er)?$")


def decouper_loi(page: str, cle: str = "loi78") -> dict:
    """La page de la CNIL → articles. Chaque alinéa devient un paragraphe, numéroté dans l'ordre
    (« loi78:45.2 » : article 45, 2e alinéa) ; une énumération 1°, 2°… donne les points de l'alinéa qui
    l'annonce (« loi78:82.1.2 »). Une loi n'a pas de titre par article : on garde le chapitre et la
    section où il se trouve."""
    from bs4 import BeautifulSoup

    soupe = BeautifulSoup(page, "html.parser")
    corps = max(soupe.select(".ctn-gen-texte-wysiswyg"), key=lambda d: len(d.get_text()))
    articles, article, plan = {}, None, {}
    for el in corps.find_all(["h2", "h3", "h4", "h5", "h6", "p", "ol", "ul"]):
        if el.find_parent(["ol", "ul", "h2", "h3", "h4", "h5", "h6"]):
            continue                    # déjà lu avec sa liste ou son titre
        texte = re.sub(r"\b(I) er\b", r"\1er", _texte(el))     # « Chapitre I<sup>er</sup> »
        if el.name in ("h2", "h3", "h4", "h5"):
            niveau = int(el.name[1])
            plan = {n: t for n, t in plan.items() if n < niveau} | {niveau: texte}
        elif el.name == "h6":
            if m := TITRE_ARTICLE.match(texte):
                titre = " › ".join(plan[n] for n in sorted(plan) if n >= 3) or plan.get(2, "")
                article = {"numero": m.group(1), "titre": titre, "partie": plan.get(2, ""), "paragraphes": []}
                articles[article["numero"]] = article
        elif article is None or not texte:
            continue
        elif el.name == "p":
            numero = str(len(article["paragraphes"]) + 1)
            article["paragraphes"].append({"id": f"{article['numero']}.{numero}", "numero": numero,
                                           "texte": texte, "points": []})
        else:
            if not article["paragraphes"]:
                article["paragraphes"].append({"id": f"{article['numero']}.1", "numero": "1", "texte": "", "points": []})
            dernier = article["paragraphes"][-1]
            for i, li in enumerate(el.find_all("li", recursive=False), start=len(dernier["points"]) + 1):
                dernier["points"].append({"id": f"{dernier['id']}.{i}", "etiquette": f"{i}°", "texte": _texte(li)})
    return _document(cle, articles)


# --- Le RGAA (fichier des critères publié par la DINUM) -----------------------------------------

LIEN_MD = re.compile(r"\[([^\]]+)\]\([^)]*\)")


def _sans_markdown(texte: str) -> str:
    return _propre(LIEN_MD.sub(r"\1", texte).replace("`", ""))


def decouper_rgaa(brut: str, cle: str = "rgaa") -> dict:
    """criteres.json → une thématique par article, un critère par paragraphe, un test par point."""
    articles = {}
    for thematique in json.loads(brut)["topics"]:
        numero = str(thematique["number"])
        paragraphes = []
        for entree in thematique["criteria"]:
            critere = entree["criterium"]
            ident = f"{numero}.{critere['number']}"
            points = [{"id": f"{ident}.{n}", "etiquette": f"Test {ident}.{n}",
                       "texte": " ".join(_sans_markdown(t) for t in (lignes if isinstance(lignes, list) else [lignes]))}
                      for n, lignes in critere.get("tests", {}).items()]
            paragraphes.append({"id": ident, "numero": str(critere["number"]), "etiquette": f"Critère {ident}",
                                "texte": _sans_markdown(critere["title"]), "points": points})
        articles[numero] = {"numero": numero, "titre": thematique["topic"], "paragraphes": paragraphes}
    return _document(cle, articles)


# --- Import -----------------------------------------------------------------------------------

def telecharger(url: str, **entetes: str) -> str:
    import httpx

    r = httpx.get(url, follow_redirects=True, timeout=120, headers={"User-Agent": "NutriScope-dossier", **entetes})
    r.raise_for_status()
    return r.text


FICHIER_SOURCE = {"jo": "{celex}.xhtml", "cnil": "{cle}.html", "rgaa": "{cle}.json"}
DECOUPEURS = {"jo": decouper, "cnil": decouper_loi, "rgaa": decouper_rgaa}


def _lire_source(cle: str, depuis: Path | None) -> str:
    meta = TEXTES[cle]
    if depuis:
        nom = FICHIER_SOURCE[meta["format"]].format(cle=cle, celex=meta.get("celex"))
        return (depuis / nom).read_text(encoding="utf-8")
    if meta["format"] == "jo":
        return telecharger(CELLAR.format(celex=meta["celex"]),
                           **{"Accept": "application/xhtml+xml", "Accept-Language": "fra"})
    return telecharger(meta["source"])


def importer(depuis: Path | None = None, destination: Path = OFFICIEL, cles: list[str] | None = None) -> list[Path]:
    destination.mkdir(parents=True, exist_ok=True)
    ecrits = []
    for cle in cles or IMPORTES:
        meta = TEXTES[cle]
        document = DECOUPEURS[meta["format"]](_lire_source(cle, depuis), cle)
        chemin = destination / f"{cle}.json"
        chemin.write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"{meta['nom']:<24} {len(document['articles'])} articles, {len(document['considerants'])} considérants, "
              f"{len(document['annexes'])} annexes : {chemin}")
        ecrits.append(chemin)
    return ecrits


# --- Lecture -------------------------------------------------------------------------------

_CACHE: dict[Path, dict] = {}


def charger(cle: str, dossier: Path = OFFICIEL) -> dict:
    """Le texte importé. Pour un texte non importé (les licences) : ses seules métadonnées."""
    if TEXTES[cle]["format"] == "lien":
        return {"cle": cle, **TEXTES[cle], "recupere_le": None, "articles": {}, "considerants": {}, "annexes": {}}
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
    parser = argparse.ArgumentParser(description="Importer les textes officiels")
    sous = parser.add_subparsers(dest="commande", required=True)
    imp = sous.add_parser("importer", help="télécharger et découper les textes")
    imp.add_argument("--depuis", type=Path,
                     help="dossier des fichiers déjà téléchargés : <CELEX>.xhtml, loi78.html, rgaa.json")
    imp.add_argument("textes", nargs="*", help=f"les textes à importer, parmi {', '.join(IMPORTES)} (tous par défaut)")
    arguments = parser.parse_args()
    if arguments.commande == "importer":
        inconnus = set(arguments.textes) - set(IMPORTES)
        if inconnus:
            parser.error(f"textes inconnus : {', '.join(sorted(inconnus))}")
        importer(arguments.depuis, cles=arguments.textes or None)


if __name__ == "__main__":
    main()
