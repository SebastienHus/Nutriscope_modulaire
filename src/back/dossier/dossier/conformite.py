"""
Le calcul de conformité : pour chaque composant de la carte et chaque règle, un état et ses preuves.

Ce qui entre :
- regles.toml             : les règles, leurs passages officiels et quand elles s'appliquent ;
- carte.toml              : les composants dessinés, et les faits des composants qui ne sont pas des modules ;
- <module>/conformite.toml : les faits d'un module et ses constats (« à faire », « non respecté ») ;
- <module>/docs/conformite/MES-*.md : les fiches de mesure, le seul moyen d'obtenir une coche verte ;
- le rapport de vérification (dossier.verifier) : résultat des tests cités, fraîcheur des fichiers, sondes.

L'état d'une règle applicable, dans l'ordre :
1. une sonde qui échoue          → ko (la sonde l'emporte sur toute déclaration) ;
2. une fiche de mesure            → ok si ses preuves tiennent, ko si un test cité échoue ou a disparu ;
3. une sonde qui passe, sans fiche → ok, preuve « sonde » ;
4. un constat déclaré             → son état (ko ou todo) et son texte ;
5. rien                           → todo.
Aucune coche verte sans preuve : c'est le principe du dossier.

Ce module ne lance rien (ni test, ni git) : il lit des fichiers. Le service tourne donc partout,
même dans un conteneur sans les dépendances des autres modules.
"""

from __future__ import annotations

import html
import json
import re
import tomllib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from . import chemins, textes

MODES = ("local", "distant")
FORCE = {"test": 3, "sonde": 3, "adr": 2, "doc": 2, "capture": 2, "code": 1}
TITRES_FICHE = {"le risque": "risque", "ce qu'on a mis en place": "mesure", "ce qui manque": "manque",
                "ce que ça ne couvre pas": "limites"}
TITRES_CLAIR = {"en une phrase": "phrase", "en clair": "clair", "pour nutriscope": "projet"}


# --- Lecture des fichiers ----------------------------------------------------------------------

def entete(texte: str) -> tuple[dict, str]:
    """Un fichier « +++ TOML +++ puis Markdown » → (en-tête, corps). Sans en-tête : ({}, texte)."""
    if not texte.startswith("+++"):
        return {}, texte
    _, brut, corps = texte.split("+++", 2)
    return tomllib.loads(brut), corps.strip()


def sections(corps: str, titres: dict[str, str]) -> dict[str, str]:
    """Le Markdown découpé par titres « ## » connus → {clé: HTML}."""
    resultat, cle, lignes = {}, None, []
    for ligne in corps.splitlines() + ["## fin"]:
        if ligne.startswith("## "):
            if cle:
                resultat[cle] = markdown_simple("\n".join(lignes))
            cle, lignes = titres.get(ligne[3:].strip().lower()), []
        elif cle:
            lignes.append(ligne)
    return resultat


def markdown_simple(texte: str) -> str:
    """Le peu de Markdown qu'on écrit dans les fiches : paragraphes, listes « - », **gras**, `code`."""
    def en_ligne(t: str) -> str:
        t = html.escape(t, quote=False)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        return re.sub(r"`(.+?)`", r"<code>\1</code>", t)

    blocs = []
    for bloc in re.split(r"\n\s*\n", texte.strip()):
        lignes = [l for l in bloc.splitlines() if l.strip()]
        if lignes and all(l.lstrip().startswith("- ") or not l.startswith("- ") and l.startswith("  ") for l in lignes) \
                and lignes[0].startswith("- "):
            elements, courant = [], []
            for l in lignes:
                if l.startswith("- "):
                    if courant:
                        elements.append(" ".join(courant))
                    courant = [l[2:].strip()]
                else:
                    courant.append(l.strip())
            elements.append(" ".join(courant))
            blocs.append("<ul>" + "".join(f"<li>{en_ligne(e)}</li>" for e in elements) + "</ul>")
        elif lignes:
            blocs.append(f"<p>{en_ligne(' '.join(l.strip() for l in lignes))}</p>")
    return "".join(blocs)


def lire_toml(chemin: Path) -> dict:
    return tomllib.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else {}


@dataclass
class Fiche:
    id: str
    titre: str
    regle: str
    module: str                 # le module où la fiche est rangée (les chemins des preuves en partent)
    composants: list[str]       # où elle s'applique sur la carte
    etat: str                   # en_place | partiel
    statut: str                 # brouillon | valide
    valide_par: str
    valide_le: str
    preuves: list[dict]
    liees: list[dict]
    sections: dict[str, str]
    chemin: str                 # relatif à la racine du dépôt


def charger_fiches(modules: Path = chemins.MODULES) -> list[Fiche]:
    fiches = []
    for fichier in sorted(modules.glob("*/docs/conformite/MES-*.md")):
        meta, corps = entete(fichier.read_text(encoding="utf-8"))
        module = fichier.parents[2].name
        fiches.append(Fiche(
            id=meta["id"], titre=meta["titre"], regle=meta["regle"], module=module,
            composants=meta.get("composants", [module]), etat=meta.get("etat", "en_place"),
            statut=meta.get("statut", "brouillon"), valide_par=meta.get("valide_par", ""),
            valide_le=str(meta.get("valide_le", "")), preuves=meta.get("preuves", []),
            liees=meta.get("liees", []), sections=sections(corps, TITRES_FICHE),
            chemin=_relatif(fichier),
        ))
    return fiches


def _relatif(chemin: Path) -> str:
    try:
        return chemin.resolve().relative_to(chemins.RACINE.resolve()).as_posix()
    except ValueError:
        return chemin.as_posix()


def chemin_preuve(module: str, ref: str, modules: Path = chemins.MODULES) -> str:
    """La référence d'une preuve (relative à son module) → chemin depuis la racine du dépôt."""
    fichier = ref.split("::")[0]
    return _relatif((modules / module / fichier).resolve())


def identifiant_test(module: str, ref: str, modules: Path = chemins.MODULES) -> str:
    """ "tests/test_x.py::test_y" du module m → l'identifiant pytest depuis la racine du dépôt."""
    fichier, _, nom = ref.partition("::")
    return f"{chemin_preuve(module, fichier, modules)}::{nom}"


def charger_regles(chemin: Path = chemins.REGLES) -> list[dict]:
    return lire_toml(chemin)["regle"]


def points_de_regle(regle: dict) -> list[str]:
    """Les points du référentiel d'où vient une règle : « rgpd:9 » pour les sources rgpd:9.1 et rgpd:9.2.a,
    plus son « explication » quand le texte n'est pas importé (« licences:odbl »)."""
    points = [s.split(".")[0] for s in regle["sources"]] + ([regle["explication"]] if regle.get("explication") else [])
    return list(dict.fromkeys(points))


def ordre_numero(numero: str) -> tuple:
    """ "20-1" → (20, 1) : les articles dans l'ordre du texte, pas dans l'ordre alphabétique."""
    return tuple(int(n) for n in re.findall(r"\d+", numero)) or (10**6, numero)


@dataclass
class Explication:
    """Un fichier sources/clair/<texte>/*.md : un point du texte (ou le texte entier) dit en langage courant."""
    texte: str
    article: str | None          # None : la présentation du texte
    titre: str
    sections: dict[str, str]
    statut: str | None
    redige_par: str | None
    relu_par: str | None
    chemin: str

    @property
    def cle(self) -> str:
        return f"{self.texte}:{self.article}"


def charger_explications(dossier: Path = chemins.CLAIR) -> list[Explication]:
    explications = []
    for fichier in sorted(dossier.glob("*/*.md")):
        meta, corps = entete(fichier.read_text(encoding="utf-8"))
        article = meta.get("article")
        explications.append(Explication(
            texte=meta.get("texte", fichier.parent.name), article=str(article) if article is not None else None,
            titre=meta.get("titre", ""), sections=sections(corps, TITRES_CLAIR), statut=meta.get("statut"),
            redige_par=meta.get("redige_par"), relu_par=meta.get("relu_par"), chemin=_relatif(fichier)))
    return explications


def charger_noeuds(carte: Path = chemins.CARTE, modules: Path = chemins.MODULES) -> tuple[list[dict], list[dict]]:
    """Les noeuds de la carte, complétés par le module.toml et le conformite.toml des modules."""
    donnees = lire_toml(carte)
    noeuds = []
    for brut in donnees["noeud"]:
        noeud = dict(brut)
        dossier = modules / noeud["id"]
        # Un dossier de src/back/ avec son conformite.toml (le routeur n'a pas de module.toml, mais en a un)
        noeud["module"] = (dossier / "conformite.toml").exists()
        if noeud["module"]:
            manifeste = lire_toml(dossier / "module.toml").get("module", {})
            conformite = lire_toml(dossier / "conformite.toml")
            noeud.setdefault("nom", noeud["id"])
            noeud.setdefault("description", manifeste.get("summary", ""))
            noeud.setdefault("genre", "service" if manifeste.get("kind", "service") == "service" else "job")
            noeud["faits"] = conformite.get("faits", [])
            noeud["constats"] = conformite.get("constat", [])
            noeud["declare_dans"] = _relatif(dossier / "conformite.toml")
        else:
            noeud.setdefault("constats", [])
            noeud["declare_dans"] = _relatif(carte)
        noeuds.append(noeud)
    return noeuds, donnees.get("lien", [])


DONNEES_ETAPE = {"sante", "perso", "tech"}


def charger_parcours(carte: Path = chemins.CARTE) -> list[dict]:
    """Les parcours de l'utilisateur. Chaque étape doit suivre un lien de la carte (dans un sens ou dans
    l'autre) : un parcours dessiné là où aucune donnée ne passe serait faux, et la page le montrerait."""
    donnees = lire_toml(carte)
    ids = {n["id"] for n in donnees["noeud"]} | {"MODELE"}
    liens = {frozenset((l["de"], l["vers"])) for l in donnees.get("lien", [])}
    parcours = []
    for brut in donnees.get("parcours", []):
        etapes = []
        for numero, etape in enumerate(brut.get("etape", []), start=1):
            ou = f"parcours {brut['id']}, étape {numero}"
            if not {etape["de"], etape["vers"]} <= ids:
                raise ValueError(f"{ou} : composant inconnu ({etape['de']} → {etape['vers']})")
            if frozenset((etape["de"], etape["vers"])) not in liens:
                raise ValueError(f"{ou} : aucun lien {etape['de']} – {etape['vers']} sur la carte")
            if etape["donnees"] not in DONNEES_ETAPE:
                raise ValueError(f"{ou} : donnees doit valoir {sorted(DONNEES_ETAPE)}")
            etapes.append({"retour": False, **etape})
        parcours.append({k: v for k, v in brut.items() if k != "etape"} | {"etapes": etapes})
    return parcours


def charger_rapport(chemin: Path = chemins.RAPPORT) -> dict | None:
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else None


# --- Le calcul -----------------------------------------------------------------------------

def applicable(regle: dict, faits: list[str], mode: str) -> bool:
    return all(f in faits for f in regle["si"]) and regle.get("mode", mode) == mode


def raison_non(regle: dict, faits: list[str], mode: str) -> str:
    if all(f in faits for f in regle["si"]) and regle.get("non_local") and mode == "local":
        return regle["non_local"]
    return regle["non"]


def statut_preuve(preuve: dict, module: str, rapport: dict | None, valide_le: str,
                  modules: Path = chemins.MODULES) -> dict:
    """Une preuve, vérifiée : statut passe | echec | absent | non_verifie | present | a_reverifier."""
    chemin = chemin_preuve(module, preuve["ref"], modules)
    resultat = {**preuve, "chemin": chemin}
    if preuve["type"] == "test":
        if rapport is None:
            resultat["statut"] = "non_verifie"
        else:
            resultat["statut"] = rapport.get("tests", {}).get(identifiant_test(module, preuve["ref"], modules), "absent")
        return resultat
    if not (chemins.RACINE / chemin).exists():
        resultat["statut"] = "absent"
        return resultat
    fichier = (rapport or {}).get("fichiers", {}).get(chemin, {})
    modifie = fichier.get("modifie_le")
    recent = fichier.get("non_commite") or (modifie and valide_le and modifie > valide_le)
    resultat["statut"] = "a_reverifier" if recent else "present"
    return resultat


def force(preuves: list[dict]) -> str | None:
    tenues = [p for p in preuves if p["statut"] in ("passe", "present", "a_reverifier", "ok")]
    meilleure = max((FORCE.get(p["type"], 0) for p in tenues), default=0)
    return {3: "forte", 2: "moyenne", 1: "faible"}.get(meilleure)


def etat_fiche(fiche: Fiche, rapport: dict | None, modules: Path = chemins.MODULES) -> dict:
    preuves = [statut_preuve(p, fiche.module, rapport, fiche.valide_le, modules) for p in fiche.preuves]
    echecs = [p for p in preuves if p["type"] == "test" and p["statut"] in ("echec", "absent")]
    tenues = [p for p in preuves if p["statut"] in ("passe", "present", "a_reverifier")]
    if echecs:
        etat, texte = "ko", "Preuve en échec : " + ", ".join(p["ref"].split("::")[-1] for p in echecs)
    elif not tenues:
        etat, texte = "todo", "Aucune preuve vérifiable pour l'instant : lancer la vérification."
    elif fiche.etat == "partiel":
        etat, texte = "todo", fiche.titre
    else:
        etat, texte = "ok", fiche.titre
    return {"etat": etat, "texte": texte, "preuves": preuves, "force": force(preuves) if etat == "ok" else None,
            "fiche": fiche.id, "a_reverifier": any(p["statut"] == "a_reverifier" for p in preuves)}


def sonde(regle_id: str, noeud: dict, rapport: dict | None) -> dict | None:
    """Le résultat d'une sonde pour cette règle et ce noeud, ou None s'il n'y en a pas."""
    sondes = (rapport or {}).get("sondes", {})
    if regle_id == "secrets" and "secrets" in sondes:
        return sondes["secrets"]
    if regle_id == "expose" and noeud.get("service_compose"):
        return sondes.get("expose", {}).get(noeud["service_compose"])
    return None


def etat_regle(regle: dict, noeud: dict, mode: str, fiches: dict, rapport: dict | None,
               modules: Path = chemins.MODULES) -> dict:
    base = {"regle": regle["id"], "preuves": [], "force": None, "fiche": None, "a_reverifier": False}
    if not applicable(regle, noeud.get("faits", []), mode):
        return {**base, "etat": "na", "texte": raison_non(regle, noeud.get("faits", []), mode)}
    resultat_sonde = sonde(regle["id"], noeud, rapport)
    preuve_sonde = None
    if resultat_sonde:
        preuve_sonde = {"type": "sonde", "ref": resultat_sonde["nom"], "montre": resultat_sonde["detail"],
                        "statut": resultat_sonde["etat"], "chemin": None}
        if resultat_sonde["etat"] == "ko":
            return {**base, "etat": "ko", "texte": resultat_sonde["detail"], "preuves": [preuve_sonde]}
    fiche = fiches.get((noeud["id"], regle["id"]))
    if fiche:
        resultat = {**base, **etat_fiche(fiche, rapport, modules)}
        if preuve_sonde:
            resultat["preuves"].insert(0, preuve_sonde)
            resultat["force"] = force(resultat["preuves"]) if resultat["etat"] == "ok" else None
        return resultat
    if preuve_sonde:
        return {**base, "etat": "ok", "texte": resultat_sonde["detail"], "preuves": [preuve_sonde], "force": "forte"}
    constat = next((c for c in noeud.get("constats", []) if c["regle"] == regle["id"]), None)
    if constat:
        return {**base, "etat": constat["etat"], "texte": constat["texte"]}
    return {**base, "etat": "todo", "texte": ""}


def expositions(noeuds: list[dict], liens: list[dict], etats: dict, mode: str) -> list[dict]:
    """Les points où des données personnelles entrent, transitent sans contrôle ou sortent de la machine."""
    par_id = {n["id"]: n for n in noeuds}
    points = []
    for lien in liens:
        source = par_id.get(lien["de"])
        if source and source.get("genre") == "externe" and lien["donnees"] in ("sante", "perso"):
            points.append({"genre": "collecte", "noeud": lien["vers"],
                           "texte": "Collecte : questions libres, photos, identifiant"})
    for lien in liens:
        if lien["de"] == "front" and _etat(etats, lien["vers"], "acces") == "ko":
            points.append({"genre": "collecte", "noeud": lien["vers"], "texte": "Routes sans contrôle d'accès"})
    if mode == "distant":
        for lien in liens:
            if lien["vers"] == "MODELE" and lien["donnees"] in ("sante", "perso"):
                points.append({"genre": "sortie", "noeud": lien["de"],
                               "texte": f"Sortie hors machine : {lien['de']} vers l'API de modèle"})
    return points


def _etat(etats: dict, noeud: str, regle: str) -> str | None:
    return next((e["etat"] for e in etats.get(noeud, []) if e["regle"] == regle), None)


@dataclass
class Dossier:
    """Tout ce que la page de conformité affiche, relu à chaque appel (les fichiers peuvent changer)."""
    modules: Path = chemins.MODULES
    carte: Path = chemins.CARTE
    regles_toml: Path = chemins.REGLES
    rapport_json: Path = chemins.RAPPORT
    clair: Path = chemins.CLAIR
    officiel: Path = chemins.OFFICIEL
    regles: list = field(init=False)

    def __post_init__(self):
        self.regles = charger_regles(self.regles_toml)

    def fiches(self) -> list[Fiche]:
        return charger_fiches(self.modules)

    def etats(self, mode: str) -> tuple[list[dict], list[dict], dict, list[dict]]:
        noeuds, liens = charger_noeuds(self.carte, self.modules)
        rapport = charger_rapport(self.rapport_json)
        fiches = {(c, f.regle): f for f in self.fiches() for c in f.composants}
        etats = {n["id"]: [etat_regle(r, n, mode, fiches, rapport, self.modules) for r in self.regles]
                 for n in noeuds if "faits" in n}
        return noeuds, liens, etats, expositions(noeuds, liens, etats, mode)

    def explications(self) -> dict[str, Explication]:
        """Les explications en clair, par point (« rgpd:9 ») ; la présentation d'un texte sous « rgpd:None »."""
        return {e.cle: e for e in charger_explications(self.clair)}

    def article(self, cle: str, numero: str) -> dict:
        """Un article : texte officiel, explication en clair (si écrite) et les règles qui le citent."""
        article = textes.charger(cle, self.officiel)["articles"][numero]
        explication = self.explications().get(f"{cle}:{numero}")
        cite_par = [r["id"] for r in self.regles if f"{cle}:{numero}" in points_de_regle(r)]
        return {
            "cle": f"{cle}:{numero}", "texte": cle, "numero": numero, "titre": article["titre"],
            "paragraphes": article["paragraphes"], "clair": explication.sections if explication else None,
            "statut_clair": explication and explication.statut, "redige_par": explication and explication.redige_par,
            "relu_par": explication and explication.relu_par, "cite_par": cite_par,
        }

    def textes(self) -> dict:
        return {cle: {k: v for k, v in textes.charger(cle, self.officiel).items()
                      if k in ("nom", "titre", "cite", "lien", "liens", "format", "celex", "version", "recupere_le", "source")}
                | {"format": textes.TEXTES[cle]["format"]}
                for cle in textes.TEXTES}

    def referentiel(self) -> list[dict]:
        """Un onglet par texte : sa présentation, ses points expliqués en clair (ceux d'où viennent les
        règles, et tous ceux qu'on a pris le temps d'expliquer), puis le texte officiel complet."""
        explications = self.explications()
        cites: dict[str, dict] = {}      # point → {règles qui le citent, passages cités}
        for regle in self.regles:
            for point in points_de_regle(regle):
                entree = cites.setdefault(point, {"cite_par": [], "passages": []})
                entree["cite_par"].append(regle["id"])
                entree["passages"] += [s.split(":")[1] for s in regle["sources"] if s.split(".")[0] == point]
        onglets = []
        for cle, meta in self.textes().items():
            document = textes.charger(cle, self.officiel)
            numeros = {k.split(":")[1] for k in list(cites) + list(explications) if k.startswith(f"{cle}:") and k != f"{cle}:None"}
            points = []
            for numero in sorted(numeros, key=ordre_numero):
                e, c = explications.get(f"{cle}:{numero}"), cites.get(f"{cle}:{numero}", {"cite_par": [], "passages": []})
                officiel = document["articles"].get(numero)
                points.append({
                    "cle": f"{cle}:{numero}", "numero": numero,
                    "titre": (e and e.titre) or (officiel or {}).get("titre", numero),
                    "titre_officiel": (officiel or {}).get("titre", ""),
                    "clair": e.sections if e else None, "statut": e and e.statut, "redige_par": e and e.redige_par,
                    "relu_par": e and e.relu_par, "fichier": e.chemin if e else None,
                    "cite_par": c["cite_par"], "passages": sorted(set(c["passages"]), key=ordre_numero),
                })
            presentation = explications.get(f"{cle}:None")
            onglets.append({
                "cle": cle, **meta,
                "presentation": presentation and {"titre": presentation.titre, **presentation.sections,
                                                  "statut": presentation.statut, "fichier": presentation.chemin},
                "points": points,
                "officiel": [document["articles"][n] for n in sorted(document["articles"], key=ordre_numero)],
                "annexes": [{"numero": n, "texte": t} for n, t in document.get("annexes", {}).items()],
            })
        return onglets

    def page(self) -> dict:
        """Les données de la page : les deux modes, le référentiel des textes et les fiches, d'un seul tenant."""
        rapport = charger_rapport(self.rapport_json)
        par_mode = {mode: self.etats(mode) for mode in MODES}
        noeuds, liens = par_mode["local"][0], par_mode["local"][1]
        fiches = {}
        for f in self.fiches():
            fiches[f.id] = {**f.__dict__, "verifiees": etat_fiche(f, rapport, self.modules)["preuves"],
                            "liees": [{**l, "chemin": chemin_preuve(f.module, l["ref"], self.modules)} for l in f.liees]}
        return {
            "textes": self.textes(),
            "referentiel": self.referentiel(),
            "regles": [{**r, "points": points_de_regle(r)} for r in self.regles],
            "noeuds": [{k: v for k, v in n.items() if k != "constats"} for n in noeuds],
            "liens": liens,
            "parcours": charger_parcours(self.carte),
            "etats": {mode: par_mode[mode][2] for mode in MODES},
            "expositions": {mode: par_mode[mode][3] for mode in MODES},
            "fiches": fiches,
            "verification": {k: rapport[k] for k in ("date", "commit", "branche", "duree_s") if k in rapport} if rapport else None,
            "genere_le": date.today().isoformat(),
        }
