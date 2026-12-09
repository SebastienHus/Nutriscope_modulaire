"""
La vérification des preuves : rejoue ce qui peut l'être et écrit le rapport lu par le dossier.

    python -m dossier.verifier            # depuis src/back/dossier, ou avec le module dans le chemin

1. Les tests cités par les fiches de mesure, et eux seuls, sont lancés avec pytest.
   Un test introuvable (renommé, supprimé) est « absent » : la coche retombe.
2. Chaque fichier de preuve : date de son dernier commit, et s'il a des modifications non commitées.
   Un fichier changé après la date de validation de sa fiche passe « à revérifier ».
3. Les sondes : aucun secret suivi par git ; ports des services publiés sur 127.0.0.1 dans compose.yml.

Il faut git, pytest et les dépendances des modules testés : la vérification tourne sur la machine
de développement (ou en intégration continue), pas dans le conteneur du dossier, qui ne fait que
lire le rapport (chemins.RAPPORT).
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import chemins
from .conformite import charger_fiches, chemin_preuve, charger_noeuds, identifiant_test

# Ce qu'on ne doit jamais trouver dans git (les exemples, eux, sont permis)
MOTIFS_SECRETS = [".env", "*.env", "secrets/*", "*/secrets/*", "*secrets.toml", "*.pem", "*.key", "*id_rsa*",
                  "*db_password*"]
PERMIS = ["*.example", "*.exemple", "*.sample"]


def _git(*arguments: str, racine: Path = chemins.RACINE) -> str:
    resultat = subprocess.run(["git", *arguments], cwd=racine, capture_output=True, text=True, encoding="utf-8")
    return resultat.stdout.strip() if resultat.returncode == 0 else ""


# --- 1. Tests ----------------------------------------------------------------------------------

def tests_cites(modules: Path = chemins.MODULES) -> list[str]:
    ids = {identifiant_test(f.module, p["ref"], modules)
           for f in charger_fiches(modules) for p in f.preuves if p["type"] == "test"}
    return sorted(ids)


def existe(identifiant: str, racine: Path = chemins.RACINE) -> bool:
    """Le fichier existe et définit bien cette fonction de test."""
    fichier, _, nom = identifiant.partition("::")
    chemin = racine / fichier
    return chemin.exists() and re.search(rf"^\s*(async\s+)?def {re.escape(nom)}\(", chemin.read_text(encoding="utf-8"),
                                         re.MULTILINE) is not None


def regrouper(resultats: dict[str, str]) -> dict[str, str]:
    """Les résultats par cas paramétré (test_x[a], test_x[b]) → un résultat par fonction de test.
    Un seul cas en échec suffit à faire échouer la preuve."""
    par_test: dict[str, str] = {}
    for identifiant, issue in resultats.items():
        base = identifiant.split("[")[0]
        if issue == "echec" or base not in par_test:
            par_test[base] = issue if par_test.get(base) != "echec" else "echec"
    return par_test


class _Collecteur:
    """Plugin pytest : retient l'issue de chaque test (préparation, exécution, nettoyage)."""

    def __init__(self):
        self.resultats: dict[str, str] = {}

    def pytest_runtest_logreport(self, report):
        if report.failed:
            self.resultats[report.nodeid] = "echec"
        elif report.when == "call" and report.passed:
            self.resultats.setdefault(report.nodeid, "passe")
        elif report.skipped:
            self.resultats.setdefault(report.nodeid, "ignore")


def lancer_tests(identifiants: list[str], racine: Path = chemins.RACINE) -> dict[str, str]:
    import pytest

    presents = [i for i in identifiants if existe(i, racine)]
    resultats = {i: "absent" for i in identifiants if i not in presents}
    if presents:
        collecteur = _Collecteur()
        dossier_courant = os.getcwd()
        os.chdir(racine)
        try:
            pytest.main(["-q", "-p", "no:cacheprovider", *presents], plugins=[collecteur])
        finally:
            os.chdir(dossier_courant)
        obtenus = regrouper(collecteur.resultats)
        for identifiant in presents:
            resultats[identifiant] = obtenus.get(identifiant, "absent")
    return resultats


# --- 2. Fraîcheur des fichiers de preuve -------------------------------------------------------

def fichiers_de_preuve(modules: Path = chemins.MODULES) -> list[str]:
    chemins_ = set()
    for fiche in charger_fiches(modules):
        chemins_.add(fiche.chemin)
        for preuve in fiche.preuves + fiche.liees:
            chemins_.add(chemin_preuve(fiche.module, preuve["ref"], modules))
    return sorted(chemins_)


def fraicheur(chemins_: list[str], racine: Path = chemins.RACINE) -> dict[str, dict]:
    modifies = {ligne[3:].strip() for ligne in _git("status", "--porcelain", racine=racine).splitlines()}
    return {chemin: {"modifie_le": _git("log", "-1", "--format=%cs", "--", chemin, racine=racine) or None,
                     "non_commite": any(chemin == m or chemin.startswith(m.rstrip("/") + "/") for m in modifies)}
            for chemin in chemins_}


# --- 3. Sondes ---------------------------------------------------------------------------------

def sonde_secrets(fichiers_suivis: list[str]) -> dict:
    trouves = [f for f in fichiers_suivis
               if any(fnmatch.fnmatch(f, m) or fnmatch.fnmatch(Path(f).name, m) for m in MOTIFS_SECRETS)
               and not any(fnmatch.fnmatch(f, p) for p in PERMIS)]
    if trouves:
        return {"nom": "git ls-files", "etat": "ko", "detail": "Fichiers secrets suivis par git : " + ", ".join(trouves)}
    return {"nom": "git ls-files", "etat": "ok", "detail": "Aucun fichier secret suivi par git."}


def ports_compose(texte: str) -> dict[str, list[str]]:
    """Les ports publiés par service dans compose.yml (lecture par indentation, sans dépendance YAML)."""
    ports: dict[str, list[str]] = {}
    section = service = None
    dans_ports = False
    for ligne in texte.splitlines():
        if not ligne.strip() or ligne.lstrip().startswith("#"):
            continue
        retrait = len(ligne) - len(ligne.lstrip())
        contenu = ligne.split(" #")[0].strip()
        if retrait == 0:
            section, service, dans_ports = contenu.rstrip(":"), None, False
        elif section == "services" and retrait == 2 and contenu.endswith(":"):
            service, dans_ports = contenu.rstrip(":"), False
            ports.setdefault(service, [])
        elif service and retrait == 4:
            dans_ports = contenu == "ports:"
        elif service and dans_ports and contenu.startswith("- "):
            ports[service].append(contenu[2:].strip().strip("\"'"))
    return ports


def sonde_expose(texte_compose: str, services: list[str]) -> dict[str, dict]:
    publies = ports_compose(texte_compose)
    resultats = {}
    for service in services:
        nom = f"compose.yml · {service}.ports"
        if service not in publies:
            resultats[service] = {"nom": nom, "etat": "ko", "detail": f"Service « {service} » absent de compose.yml."}
            continue
        ouverts = [p for p in publies[service] if not p.startswith("127.0.0.1:")]
        if ouverts:
            resultats[service] = {"nom": nom, "etat": "ko", "detail": "Port publié sur toutes les interfaces : " + ", ".join(ouverts)}
        else:
            resultats[service] = {"nom": nom, "etat": "ok",
                                  "detail": "Publié sur 127.0.0.1 seulement : " + (", ".join(publies[service]) or "aucun port publié")}
    return resultats


# --- Le rapport --------------------------------------------------------------------------------

def verifier(racine: Path = chemins.RACINE, modules: Path = chemins.MODULES, sortie: Path = chemins.RAPPORT) -> dict:
    debut = time.monotonic()
    identifiants = tests_cites(modules)
    services = [n["service_compose"] for n in charger_noeuds(modules=modules)[0] if n.get("service_compose")]
    compose = racine / "compose.yml"
    rapport = {
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "commit": _git("rev-parse", "--short", "HEAD", racine=racine) or None,
        "branche": _git("branch", "--show-current", racine=racine) or None,
        "tests": lancer_tests(identifiants, racine),
        "fichiers": fraicheur(fichiers_de_preuve(modules), racine),
        "sondes": {
            "secrets": sonde_secrets(_git("ls-files", racine=racine).splitlines()),
            "expose": sonde_expose(compose.read_text(encoding="utf-8") if compose.exists() else "", services),
        },
    }
    rapport["duree_s"] = round(time.monotonic() - debut, 1)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(json.dumps(rapport, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return rapport


def main() -> None:
    rapport = verifier()
    tests = rapport["tests"]
    print(f"\nVérification du {rapport['date']} (commit {rapport['commit']}, {rapport['duree_s']} s)")
    for issue in ("passe", "echec", "absent", "ignore"):
        noms = [t for t, i in tests.items() if i == issue]
        if noms:
            print(f"  tests {issue:<7} {len(noms)}" + "".join(f"\n    - {n}" for n in noms if issue != "passe"))
    for nom, resultat in [("secrets", rapport["sondes"]["secrets"]), *rapport["sondes"]["expose"].items()]:
        print(f"  sonde {nom:<9} {resultat['etat']} : {resultat['detail']}")
    print(f"Rapport : {chemins.RAPPORT}")
    sys.exit(1 if any(i in ("echec", "absent") for i in tests.values()) else 0)


if __name__ == "__main__":
    main()
