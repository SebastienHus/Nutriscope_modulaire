"""
Page « Gestion de projet » : une mise en situation, les mêmes tâches faites seul puis en équipe.

Route : GET /api/dossier/projet. Le module `dossier` lit projet.toml et calcule le chemin critique et
les deux plannings ; ici, on ne fait que dessiner :

    Réseau PERT   qui doit être fini avant quoi, le chemin critique en rouge (st.graphviz_chart) ;
    Gantt         les deux plannings sur la même échelle de jours (Altair, fourni avec Streamlit) ;
    Kanban        le tableau tel qu'il serait au jour choisi d'un scénario (à faire, en cours, fait).

Le Kanban n'est pas un outil de suivi : seul, déplacer des tickets n'apprend rien à personne. C'est
une photo, pour montrer ce que l'outil donnerait à un jour donné.
"""

import altair as alt
import pandas as pd
import streamlit as st

import ui
from passerelle import appeler

ROUGE = "#c0352b"
COULEURS_LOTS = ["#2e7d32", "#1c7ed6", "#7b5bd6", "#c2185b", "#ef8f00", "#5f7378"]

st.title("📅 Gestion de projet")
st.caption("Une mise en situation : les mêmes tâches, faites seul comme ce projet, puis par une équipe. "
           "Les durées sont des estimations en jours de travail.")

r = appeler("GET", "/api/dossier/projet")
if not r.ok:
    ui.afficher_erreur(r)
    st.stop()

P = r.donnees
TACHES = {t["id"]: t for t in P["taches"]}
LOTS = {l["id"]: l["nom"] for l in P["lots"]}
ROLES = {r["id"]: r["nom"] for r in P["roles"]} | {"equipe": "Toute l'équipe", "moi": "Moi"}
SCENARIOS = {s["id"]: s for s in P["scenarios"]}
seul, equipe = SCENARIOS["seul"], SCENARIOS["equipe"]

a, b, c = st.columns(3)
a.metric("Seul", f"{seul['duree']} jours", help="Une seule personne : toutes les tâches à la suite.")
b.metric(equipe["nom"], f"{equipe['duree']} jours", f"{equipe['duree'] - seul['duree']} jours", delta_color="inverse",
         help="Chacun sur son rôle ; une tâche « toute l'équipe » occupe tout le monde.")
c.metric("Minimum théorique", f"{P['duree_minimale']} jours",
         help="La longueur du chemin critique : même avec autant de monde qu'on veut, on ne fait pas plus court.")

pert, gantt, kanban = st.tabs(["Réseau PERT", "Gantt : seul et en équipe", "Kanban"])


# --- Réseau PERT -------------------------------------------------------------------------------

def couper(texte: str, largeur: int = 18) -> str:
    """Le titre sur plusieurs lignes : des boîtes étroites gardent le dessin lisible une fois mis à l'échelle."""
    lignes, ligne = [], ""
    for mot in texte.split():
        if ligne and len(ligne) + 1 + len(mot) > largeur:
            lignes.append(ligne)
            ligne = mot
        else:
            ligne = f"{ligne} {mot}".strip()
    return "\\n".join(lignes + [ligne])


def dot() -> str:
    couleur = {l: COULEURS_LOTS[i % len(COULEURS_LOTS)] for i, l in enumerate(LOTS)}
    # De haut en bas : ce qui doit être fait d'abord est en haut, les modules en parallèle sur une rangée
    lignes = ['digraph { rankdir=TB; bgcolor="transparent"; nodesep=0.18; ranksep=0.35;',
              'node [shape=box, style="rounded,filled", fillcolor="white", fontname="Segoe UI", fontsize=15, margin="0.12,0.06"];',
              'edge [color="#93a3a8", arrowsize=0.7];']
    for t in P["taches"]:
        critique = t["critique"]
        bord = ROUGE if critique else couleur[t["lot"]]
        marge = "critique" if critique else f"marge {t['marge']} j"
        titre = couper(t["titre"].replace('"', "'"))
        lignes.append(f'"{t["id"]}" [label="{titre}\\n{t["duree"]} j, {marge}", color="{bord}", '
                      f'penwidth={2.6 if critique else 1.3}{", peripheries=2" if t["contrat"] else ""}];')
    for t in P["taches"]:
        for avant in t["apres"]:
            rouge = TACHES[avant]["critique"] and t["critique"] and \
                TACHES[avant]["plus_tot"] + TACHES[avant]["duree"] == t["plus_tot"]
            style = f' [color="{ROUGE}", penwidth=2.2]' if rouge else ""
            lignes.append(f'"{avant}" -> "{t["id"]}"{style};')
    return "\n".join(lignes + ["}"])


with pert:
    st.markdown("Chaque flèche dit **« doit être fini avant »**. Le **chemin critique**, en rouge, est la plus "
                "longue chaîne : tout retard sur l'une de ces tâches retarde la fin du projet. Les autres ont "
                "une marge. Le double cadre marque les **contrats d'échange** : une fois les formats fixés, "
                "chaque module avance avec des données bidon au bon format.")
    st.graphviz_chart(dot(), width="stretch")


# --- Gantt -------------------------------------------------------------------------------------

def diagramme(scenario: dict, par: str) -> alt.Chart:
    lignes = [{"Tâche": TACHES[p["id"]]["titre"], "Lot": LOTS[TACHES[p["id"]]["lot"]],
               "Qui": ROLES[TACHES[p["id"]]["qui"]] if par == "personne" else ROLES[p["qui"]],
               "Début": p["debut"], "Fin": p["fin"], "Durée": TACHES[p["id"]]["duree"],
               "Critique": "oui" if TACHES[p["id"]]["critique"] else "non"} for p in scenario["planning"]]
    df = pd.DataFrame(lignes)
    axe_y = "Qui" if par == "personne" else "Tâche"
    ordre = list(dict.fromkeys(df.sort_values("Début")[axe_y]))
    return alt.Chart(df).mark_bar(cornerRadius=3, height={"band": 0.75}).encode(
        x=alt.X("Début:Q", title="jours", scale=alt.Scale(domain=[0, seul["duree"]])),
        x2="Fin:Q",
        # labelOverlap=False : sans ça, Altair masque une étiquette sur deux quand les lignes sont serrées
        y=alt.Y(f"{axe_y}:N", sort=ordre, title=None, axis=alt.Axis(labelLimit=280, labelOverlap=False)),
        color=alt.Color("Lot:N", scale=alt.Scale(domain=list(LOTS.values()), range=COULEURS_LOTS[:len(LOTS)]),
                        legend=alt.Legend(orient="bottom", title=None, labelLimit=0)),
        stroke=alt.condition(alt.datum.Critique == "oui", alt.value(ROUGE), alt.value(None)),
        strokeWidth=alt.condition(alt.datum.Critique == "oui", alt.value(2.5), alt.value(0)),
        tooltip=["Tâche", "Lot", "Qui", "Début", "Fin", "Durée", "Critique"],
    ).properties(height=max(160, 30 * len(ordre)))


with gantt:
    st.markdown("Les deux plannings sont sur **la même échelle** : on voit d'un coup d'œil ce que le parallèle "
                "fait gagner. Bord rouge : tâche du chemin critique.")
    st.subheader(f"{seul['nom']} : {seul['duree']} jours")
    st.caption("Une seule personne : même ce qui pourrait se faire en parallèle se fait à la suite.")
    st.altair_chart(diagramme(seul, "tache"), width="stretch")

    st.subheader(f"{equipe['nom']} : {equipe['duree']} jours")
    par = st.radio("Ranger par", ["tâche", "personne"], horizontal=True, key="gantt_par")
    st.altair_chart(diagramme(equipe, "personne" if par == "personne" else "tache"), width="stretch")

    charge = {}
    for t in P["taches"]:
        if t["qui"] != "equipe":
            charge[t["qui"]] = charge.get(t["qui"], 0) + t["duree"]
    goulot = max(charge, key=charge.get)
    st.markdown(f"""
**Ce qui reste à la suite, même à {equipe['personnes']}** : le cadrage (on ne découpe pas le travail avant de \
savoir quoi faire), les contrats d'échange, le gel du découpage entraînement / test, puis l'intégration, \
la conformité et la recette.

**Pourquoi {equipe['duree']} jours et pas {P['duree_minimale']}** : le chemin critique suppose autant de monde \
qu'on veut. Ici, le rôle *{ROLES[goulot]}* a {charge[goulot]} jours de travail à faire seul : c'est lui le \
goulot. Pour gagner encore, il faudrait une deuxième personne sur ce rôle, pas plus de monde ailleurs.
""")


# --- Kanban ------------------------------------------------------------------------------------

with kanban:
    st.markdown("Le tableau tel qu'il serait **au jour choisi**, dans l'un des deux scénarios. En vrai, ce sont "
                "les personnes qui déplacent les tickets ; seul, l'exercice perd son intérêt.")
    choix = st.radio("Scénario", [seul["nom"], equipe["nom"]], index=1, horizontal=True, key="kanban_scenario")
    scenario = seul if choix == seul["nom"] else equipe
    jour = st.slider("Jour", 0, scenario["duree"], min(20, scenario["duree"]), key=f"kanban_jour_{scenario['id']}")
    colonnes = {"À faire": [], "En cours": [], "Fait": []}
    for p in scenario["planning"]:
        etat = "Fait" if p["fin"] <= jour else "En cours" if p["debut"] <= jour else "À faire"
        colonnes[etat].append(p)
    for col, (titre, cartes) in zip(st.columns(3), colonnes.items()):
        col.markdown(f"**{titre}** · {len(cartes)}")
        for p in sorted(cartes, key=lambda x: x["debut"]):
            t = TACHES[p["id"]]
            with col.container(border=True):
                st.markdown(f"{'🔴 ' if t['critique'] else ''}**{t['titre']}**")
                st.caption(f"{ROLES[p['qui']]} · jours {p['debut']} → {p['fin']}"
                           + (f" · module `{t['module']}`" if t.get("module") else ""))

ui.pied_de_page()
