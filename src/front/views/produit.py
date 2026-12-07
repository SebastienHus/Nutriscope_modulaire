"""
Page « Chercher un produit » : le parcours du TP 24, mis en page d'après la fiche du schéma
(écran ordinateur ; les écrans téléphone iront dans l'app mobile, voir FICHE_EVOLUTION_MOBILE.md).

    ┌ recherche ──────────────┐
    │ LETTRE    │ ALTERNATIVE │   la lettre du produit | le meilleur substitut
    │ COMPLÉMENT INFOS        │   pourquoi ce score, valeurs, ingrédients
    └ [mode dev] ─────────────┘   admin seulement : autres candidats, autres substituts, JSON

1. Nom ou code-barres → GET /api/chat/api/produits?q=… (catalogue DuckDB de `chat`, sans
   modèle de langage, ~10 ms). Un seul résultat : il est choisi d'office.
2. La fiche : GET /api/produits/api/v1/products/{code}. Si ce module est indisponible (base
   arrêtée), on affiche la fiche trouvée à l'étape 1 : le parcours continue en mode réduit.
3. Le score expliqué : GET …/{code}/score (partiel : un produit sans Nutri-Score n'est pas prédit)
4. Les alternatives : GET …/{code}/substitutes?n=5 ; la première est mise en avant, les autres
   sont pour le mode dev (« les autres produits qui auraient pu être proposés »).
"""

import streamlit as st

import ui
from passerelle import appeler

PRODUITS = "/api/produits/api/v1/products"
NB_SUBSTITUTS = 5
NOMS = {"kcal": ("Énergie", "kcal"), "lipides": ("Matières grasses", "g"), "satures": ("dont saturées", "g"),
        "sucres": ("Sucres", "g"), "sel": ("Sel", "g"), "fibres": ("Fibres", "g"),
        "proteines": ("Protéines", "g"), "fruits_legumes_pct": ("Fruits, légumes, légumineuses", "%"),
        "fruits_legumes": ("Fruits, légumes, légumineuses", "%")}


def nom_et_unite(cle: str) -> tuple[str, str]:
    return NOMS.get(cle, (cle, ""))


def tableau_valeurs(nutriments: dict, niveaux: dict | None = None) -> None:
    niveaux = niveaux or {}
    st.table({nom_et_unite(cle)[0]: ui.nombre(valeur, nom_et_unite(cle)[1])
              + (f"  ({niveaux[cle]})" if niveaux.get(cle) else "") for cle, valeur in nutriments.items()})


def choisir(code: str) -> None:
    st.session_state["code_choisi"] = code


st.title("🔎 Chercher un produit")

with st.form("recherche"):
    saisie = st.text_input("Nom du produit ou code-barres", placeholder="Ex. : Nutella, ou 3017620422003")
    lancer = st.form_submit_button("Chercher")

if lancer and len(saisie.strip()) >= 2:
    st.session_state.pop("code_choisi", None)
    with st.spinner("Recherche dans le catalogue…"):
        st.session_state["candidats"] = appeler("GET", "/api/chat/api/produits",
                                                params={"q": saisie.strip(), "limit": 10})
elif lancer:
    st.info("Tapez au moins 2 caractères.")

# --- Choisir parmi les fiches trouvées ------------------------------------------------------
candidats = st.session_state.get("candidats")
trouves = {}   # code → fiche du catalogue de chat, gardée pour le mode réduit
if candidats is not None:
    if not candidats.ok:
        ui.afficher_erreur(candidats)
    elif not candidats.donnees["produits"]:
        st.info("Aucun produit ne correspond à cette recherche.")
    else:
        trouves = {f["code"]: f for f in candidats.donnees["produits"]}
        if len(trouves) == 1:
            choisir(next(iter(trouves)))
        else:
            total = candidats.donnees["total"]
            options = {" — ".join(x for x in (f.get("nom") or f["code"], f.get("marque")) if x)
                       + f"  (Nutri-Score {f.get('nutriscore') or '?'})": f["code"] for f in trouves.values()}
            titre = f"{total} produit(s) trouvé(s)" + (f", les {len(trouves)} premiers" if total > len(trouves) else "")
            choix = st.radio(titre, list(options), index=None)
            if choix:
                choisir(options[choix])

# --- La fiche : LETTRE | ALTERNATIVE, puis COMPLÉMENT INFOS ----------------------------------
code = st.session_state.get("code_choisi")
reponses = {}
if candidats is not None:
    reponses["recherche"] = candidats

if code:
    with st.spinner("Chargement de la fiche…"):
        fiche = appeler("GET", f"{PRODUITS}/{code}")
    reponses["fiche"] = fiche
    st.divider()

    if not fiche.ok:
        # Mode réduit : la fiche du catalogue de chat, sans score détaillé ni alternatives
        ui.afficher_erreur(fiche)
        carte = trouves.get(code)
        if carte is not None:
            st.caption("Affichage réduit : la fiche du catalogue de l'assistant.")
            lettre, infos = st.columns(2)
            with lettre:
                st.markdown(ui.badge_nutriscore(carte.get("nutriscore"), gros=True),
                            unsafe_allow_html=True)
            with infos:
                st.subheader(carte.get("nom") or "Produit sans nom")
                st.caption(" · ".join(str(x) for x in (carte.get("marque"), carte.get("rayon"),
                                                       f"code {carte['code']}") if x))
            tableau_valeurs(carte["nutriments"], carte.get("niveaux"))
    else:
        p = fiche.donnees
        with st.spinner("Recherche d'alternatives…"):
            subs = appeler("GET", f"{PRODUITS}/{code}/substitutes", params={"n": NB_SUBSTITUTS})
        reponses["substituts"] = subs

        colonne_lettre, colonne_alternative = st.columns(2)
        with colonne_lettre:
            with st.container(border=True):
                st.markdown(ui.badge_nutriscore(p.get("nutriscore"), gros=True),
                            unsafe_allow_html=True)
                st.markdown(f"**{p.get('nom') or 'Produit sans nom'}**")
                st.caption(" · ".join(str(x) for x in (p.get("marque"), p.get("quantite"), f"code {p['code']}") if x))
        with colonne_alternative:
            with st.container(border=True):
                st.markdown("**Mieux noté**")
                if not subs.ok:
                    ui.afficher_erreur(subs)
                elif not subs.donnees["substituts"]:
                    st.caption("Pas d'alternative mieux notée : produit déjà bien classé, ou rien d'assez proche.")
                else:
                    meilleur = subs.donnees["substituts"][0]
                    st.markdown(ui.badge_nutriscore(meilleur.get("nutriscore")), unsafe_allow_html=True)
                    st.markdown(f"{meilleur.get('nom') or meilleur['code']}  \n{meilleur.get('marque') or ''}")
                    st.button("Voir ce produit", key=f"voir_{meilleur['code']}", on_click=choisir,
                              args=(meilleur["code"],))

        # Compléments d'information
        if p.get("donnees_incompletes"):
            st.caption("⚠️ Données incomplètes : certaines valeurs ne sont pas renseignées dans Open Food Facts.")
        onglet_score, onglet_valeurs, onglet_ingredients = st.tabs(["Pourquoi ce score", "Valeurs pour 100 g",
                                                                     "Ingrédients"])
        with onglet_score:
            score = appeler("GET", f"{PRODUITS}/{code}/score")
            reponses["score"] = score
            if not score.ok:
                ui.afficher_erreur(score)
            else:
                ui.bandeau_partiel(score)
                s = score.donnees
                if s.get("score_nutriscore") is not None:
                    st.metric("Points Nutri-Score", s["score_nutriscore"], help="Plus c'est bas, mieux c'est.")
                gauche, droite = st.columns(2)
                gauche.markdown("**À limiter** (aggrave le score)")
                for cle, valeur in s["a_limiter"].items():
                    gauche.write(f"🔴 {nom_et_unite(cle)[0]} : {ui.nombre(valeur, nom_et_unite(cle)[1])}")
                droite.markdown("**À favoriser** (améliore le score)")
                for cle, valeur in s["a_favoriser"].items():
                    droite.write(f"🟢 {nom_et_unite(cle)[0]} : {ui.nombre(valeur, nom_et_unite(cle)[1])}")
        with onglet_valeurs:
            tableau_valeurs(p["nutriments"])
        with onglet_ingredients:
            st.write(p.get("ingredients") or "Liste d'ingrédients non renseignée.")

# --- Mode dev : ce qui aurait pu être proposé, et les réponses brutes ------------------------
autres = {}
if trouves:
    autres["Tous les produits trouvés"] = [{"code": f["code"], "nom": f.get("nom"), "nutriscore": f.get("nutriscore")}
                                           for f in trouves.values()]
subs = reponses.get("substituts")
if subs is not None and subs.ok and len(subs.donnees["substituts"]) > 1:
    autres["Les autres substituts (non affichés)"] = subs.donnees["substituts"][1:]
if reponses:
    ui.panneau_dev("Les coulisses de la recherche", reponses, **autres)

ui.pied_de_page()
