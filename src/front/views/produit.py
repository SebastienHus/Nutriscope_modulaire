"""
Page « Chercher un produit » : le parcours du TP 24.

1. On tape un nom ou un code-barres → GET /api/chat/api/produits?q=… (catalogue DuckDB de
   `chat`, sans modèle de langage, ~10 ms). Un seul résultat : il est choisi d'office.
2. La fiche : GET /api/produits/api/v1/products/{code}. Si ce module est indisponible (base
   arrêtée), on affiche la fiche trouvée à l'étape 1 : le parcours continue en mode réduit.
3. Le score expliqué : GET …/{code}/score (partiel : un produit sans Nutri-Score n'est pas prédit)
4. Les alternatives : GET …/{code}/substitutes?n=3
"""

import streamlit as st

import ui
from api import appeler

PRODUITS = "/api/produits/api/v1/products"
NOMS = {"kcal": ("Énergie", "kcal"), "lipides": ("Matières grasses", "g"), "satures": ("dont saturées", "g"),
        "sucres": ("Sucres", "g"), "sel": ("Sel", "g"), "fibres": ("Fibres", "g"),
        "proteines": ("Protéines", "g"), "fruits_legumes_pct": ("Fruits, légumes, légumineuses", "%")}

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
            st.session_state["code_choisi"] = next(iter(trouves))
        else:
            total = candidats.donnees["total"]
            options = {" — ".join(x for x in (f.get("nom") or f["code"], f.get("marque")) if x)
                       + f"  (Nutri-Score {f.get('nutriscore') or '?'})": f["code"] for f in trouves.values()}
            choix = st.radio(f"{total} produit(s) trouvé(s)" + (f", les {len(trouves)} premiers" if total > len(trouves)
                                                                   else ""), list(options), index=None)
            if choix:
                st.session_state["code_choisi"] = options[choix]

# --- La fiche, le score expliqué, les alternatives -------------------------------------------
code = st.session_state.get("code_choisi")
if code:
    with st.spinner("Chargement de la fiche…"):
        fiche = appeler("GET", f"{PRODUITS}/{code}")
    if not fiche.ok:
        ui.afficher_erreur(fiche)
        carte = trouves.get(code)
        if carte is None:
            st.stop()
        # Mode réduit : la fiche du catalogue de chat, sans score détaillé ni alternatives
        st.caption("Affichage réduit : la fiche du catalogue de l'assistant.")
        colonne_badge, colonne_titre = st.columns([1, 6])
        colonne_badge.markdown(ui.badge_nutriscore(carte.get("nutriscore")), unsafe_allow_html=True)
        colonne_titre.subheader(carte.get("nom") or "Produit sans nom")
        colonne_titre.caption(" · ".join(str(x) for x in (carte.get("marque"), carte.get("rayon"),
                                                          f"code {carte['code']}") if x))
        niveaux = carte.get("niveaux") or {}
        st.table({NOMS.get(cle, (cle, ""))[0]: f"{ui.nombre(valeur, NOMS.get(cle, ('', ''))[1])}"
                  + (f"  ({niveaux[cle]})" if niveaux.get(cle) else "")
                  for cle, valeur in carte["nutriments"].items()})
        ui.pied_de_page()
        st.stop()

    p = fiche.donnees
    st.divider()
    colonne_badge, colonne_titre = st.columns([1, 6])
    colonne_badge.markdown(ui.badge_nutriscore(p.get("nutriscore")), unsafe_allow_html=True)
    colonne_titre.subheader(p.get("nom") or "Produit sans nom")
    colonne_titre.caption(" · ".join(str(x) for x in (p.get("marque"), p.get("quantite"), p.get("rayon"),
                                                      f"code {p['code']}") if x))
    if p.get("donnees_incompletes"):
        st.caption("⚠️ Données incomplètes : certaines valeurs ne sont pas renseignées dans Open Food Facts.")

    onglet_score, onglet_valeurs, onglet_alternatives = st.tabs(["Pourquoi ce score", "Valeurs pour 100 g",
                                                                  "Mieux noté"])

    with onglet_score:
        score = appeler("GET", f"{PRODUITS}/{code}/score")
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
                nom, unite = NOMS.get(cle, (cle, ""))
                gauche.write(f"🔴 {nom} : {ui.nombre(valeur, unite)}")
            droite.markdown("**À favoriser** (améliore le score)")
            for cle, valeur in s["a_favoriser"].items():
                nom, unite = NOMS.get(cle, (cle, ""))
                droite.write(f"🟢 {nom} : {ui.nombre(valeur, unite)}")
            ui.latence(score)

    with onglet_valeurs:
        lignes = {NOMS.get(cle, (cle, ""))[0]: ui.nombre(valeur, NOMS.get(cle, ("", ""))[1])
                  for cle, valeur in p["nutriments"].items()}
        st.table(lignes)
        if p.get("ingredients"):
            with st.expander("Ingrédients"):
                st.write(p["ingredients"])
        ui.latence(fiche)

    with onglet_alternatives:
        with st.spinner("Recherche d'alternatives…"):
            subs = appeler("GET", f"{PRODUITS}/{code}/substitutes", params={"n": 3})
        if not subs.ok:
            ui.afficher_erreur(subs)
        elif not subs.donnees["substituts"]:
            st.info("Pas d'alternative mieux notée : produit déjà bien classé, ou rien d'assez proche.")
        else:
            for sub in subs.donnees["substituts"]:
                badge, texte, bouton = st.columns([1, 6, 2])
                badge.markdown(ui.badge_nutriscore(sub.get("nutriscore")), unsafe_allow_html=True)
                texte.markdown(f"**{sub.get('nom') or sub['code']}**  \n{sub.get('marque') or ''}")
                if bouton.button("Voir", key=f"voir_{sub['code']}"):
                    st.session_state["code_choisi"] = sub["code"]
                    st.session_state["candidats"] = None
                    st.rerun()
            ui.latence(subs)

ui.pied_de_page()
