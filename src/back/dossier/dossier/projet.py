"""
Le plan du projet (projet.toml) : chemin critique et plannings, pour la page « Gestion de projet ».

- Chemin critique (méthode PERT / CPM) : pour chaque tâche, le plus tôt et le plus tard où elle peut
  commencer sans retarder la fin. Marge nulle = tâche critique. La durée minimale du projet est celle
  qu'on obtiendrait avec autant de personnes qu'on veut : on ne peut pas faire plus court.
- Plannings : les mêmes tâches avec des personnes en nombre limité. Chaque personne fait une tâche à
  la fois ; une tâche « equipe » occupe tout le monde. Seul, tout se fait à la suite ; à quatre, les
  modules partent en parallèle une fois les contrats fixés.

Pur : lit un fichier, ne touche à rien d'autre.
"""

from __future__ import annotations

from pathlib import Path

from . import chemins
from .conformite import lire_toml

EQUIPE = "equipe"
SEUL = "moi"


def charger(chemin: Path = chemins.PROJET) -> dict:
    """Le plan, vérifié : lots et rôles connus, dépendances existantes, aucune boucle."""
    plan = lire_toml(chemin)
    lots, roles = {l["id"] for l in plan["lot"]}, {r["id"] for r in plan["role"]}
    ids = [t["id"] for t in plan["tache"]]
    if len(ids) != len(set(ids)):
        raise ValueError("deux tâches ont le même id")
    for t in plan["tache"]:
        if t["lot"] not in lots:
            raise ValueError(f"tâche {t['id']} : lot inconnu {t['lot']}")
        if t["qui"] != EQUIPE and t["qui"] not in roles:
            raise ValueError(f"tâche {t['id']} : rôle inconnu {t['qui']}")
        if not set(t["apres"]) <= set(ids):
            raise ValueError(f"tâche {t['id']} : dépend d'une tâche inconnue {sorted(set(t['apres']) - set(ids))}")
        if t["duree"] <= 0:
            raise ValueError(f"tâche {t['id']} : durée nulle ou négative")
    ordre_topologique(plan["tache"])   # lève sur une boucle
    return plan


def ordre_topologique(taches: list[dict]) -> list[dict]:
    """Les tâches rangées pour que chacune vienne après ce dont elle dépend (ordre du fichier gardé sinon)."""
    restantes, faites, ordre = list(taches), set(), []
    while restantes:
        pretes = [t for t in restantes if set(t["apres"]) <= faites]
        if not pretes:
            raise ValueError(f"boucle de dépendances entre {sorted(t['id'] for t in restantes)}")
        for t in pretes:
            ordre.append(t)
            faites.add(t["id"])
        restantes = [t for t in restantes if t["id"] not in faites]
    return ordre


def chemin_critique(taches: list[dict]) -> dict:
    """Dates au plus tôt et au plus tard (en jours depuis le début), marge et tâches critiques."""
    ordre = ordre_topologique(taches)
    tot, fin_tot = {}, {}
    for t in ordre:
        tot[t["id"]] = max((fin_tot[a] for a in t["apres"]), default=0)
        fin_tot[t["id"]] = tot[t["id"]] + t["duree"]
    duree = max(fin_tot.values())
    suivantes = {t["id"]: [s["id"] for s in taches if t["id"] in s["apres"]] for t in taches}
    tard, fin_tard = {}, {}
    for t in reversed(ordre):
        fin_tard[t["id"]] = min((tard[s] for s in suivantes[t["id"]]), default=duree)
        tard[t["id"]] = fin_tard[t["id"]] - t["duree"]
    dates = {t["id"]: {"plus_tot": tot[t["id"]], "plus_tard": tard[t["id"]], "marge": tard[t["id"]] - tot[t["id"]],
                       "critique": tard[t["id"]] == tot[t["id"]]} for t in taches}
    return {"duree": duree, "dates": dates, "critiques": [t["id"] for t in ordre if dates[t["id"]]["critique"]]}


def planning(taches: list[dict], personnes: list[str], marges: dict[str, int]) -> list[dict]:
    """Les tâches posées sur le calendrier avec ces personnes (une par rôle ; [SEUL] : une seule pour tout).

    À chaque pas, parmi les tâches dont tout l'amont est planifié, on place celle qui peut commencer le
    plus tôt ; à égalité, la moins de marge (la critique d'abord), puis l'ordre du fichier."""
    seul = personnes == [SEUL]
    libre = {p: 0 for p in personnes}
    fin, rang, places = {}, {t["id"]: i for i, t in enumerate(taches)}, []
    restantes = list(taches)

    def occupe(t: dict) -> list[str]:
        return personnes if seul or t["qui"] == EQUIPE else [t["qui"]]

    def debut(t: dict) -> int:
        return max([fin[a] for a in t["apres"]] + [libre[p] for p in occupe(t)])

    while restantes:
        pretes = [t for t in restantes if all(a in fin for a in t["apres"])]
        t = min(pretes, key=lambda x: (debut(x), marges[x["id"]], rang[x["id"]]))
        d = debut(t)
        fin[t["id"]] = d + t["duree"]
        for p in occupe(t):
            libre[p] = fin[t["id"]]
        places.append({"id": t["id"], "debut": d, "fin": fin[t["id"]],
                       "qui": SEUL if seul else t["qui"]})
        restantes.remove(t)
    return places


def page(chemin: Path = chemins.PROJET) -> dict:
    """Tout ce que la page affiche : tâches, chemin critique, et les deux scénarios."""
    plan = charger(chemin)
    taches = plan["tache"]
    cpm = chemin_critique(taches)
    marges = {i: d["marge"] for i, d in cpm["dates"].items()}
    roles = [r["id"] for r in plan["role"]]
    scenarios = []
    for ident, nom, personnes in (("seul", "Seul, comme ce projet", [SEUL]),
                                  ("equipe", f"En équipe de {len(roles)}", roles)):
        places = planning(taches, personnes, marges)
        scenarios.append({"id": ident, "nom": nom, "personnes": len(personnes),
                          "duree": max(p["fin"] for p in places), "planning": places})
    return {
        "titre": plan.get("titre", ""),
        "lots": plan["lot"],
        "roles": plan["role"],
        "taches": [{"contrat": False, "module": None, **t, **cpm["dates"][t["id"]]} for t in taches],
        "duree_minimale": cpm["duree"],
        "chemin_critique": cpm["critiques"],
        "scenarios": scenarios,
    }
