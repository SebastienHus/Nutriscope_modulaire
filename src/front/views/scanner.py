"""
Page « Lire une étiquette » : le module `scanner` (le mien, TP 18).

Route : POST /api/scanner/etiquettes, la photo en multipart, champ « image ».
Partiellement implémenté pour l'instant (palier 1 : la lecture seule) : le routeur le signale
par l'en-tête X-Implementation: partial, et le bandeau dit ce qui manque.
"""

import streamlit as st

import ui
from passerelle import appeler

NOMS = {"kj": ("Énergie", "kJ"), "kcal": ("Énergie", "kcal"), "lipides": ("Matières grasses", "g"),
        "satures": ("dont saturées", "g"), "glucides": ("Glucides", "g"), "sucres": ("dont sucres", "g"),
        "fibres": ("Fibres", "g"), "proteines": ("Protéines", "g"), "sel": ("Sel", "g")}
STATUTS = {"verifie": "✅ retrouvé dans le catalogue", "non_verifie": "🟡 lu, mais pas recoupé avec le catalogue",
           "illisible": "❌ rien n'a pu être lu"}

st.title("📷 Lire une étiquette")
st.write("Envoyez la photo du tableau nutritionnel : le modèle de vision en recopie les valeurs, "
         "sans rien inventer (une valeur illisible reste vide).")

photo = st.file_uploader("Photo de l'étiquette", type=["jpg", "jpeg", "png", "webp"])
if photo and st.button("Lire l'étiquette"):
    with st.spinner("Lecture de l'étiquette (plusieurs secondes)…"):
        st.session_state["lecture"] = appeler("POST", "/api/scanner/etiquettes",
                                              files={"image": (photo.name, photo.getvalue(), photo.type)})

r = st.session_state.get("lecture")
if r is not None:
    if not r.ok:
        ui.afficher_erreur(r)
    else:
        ui.bandeau_partiel(r)
        lu = r.donnees
        image, resultat = st.columns([2, 3])
        if photo:
            image.image(photo)
        resultat.markdown(f"**{STATUTS.get(lu['statut'], lu['statut'])}**")
        produit = lu.get("produit") or {}
        if any(produit.values()):
            resultat.write(" · ".join(str(v) for v in produit.values() if v))
        base = lu.get("base") or "base non lue"
        lignes = {}
        for cle, valeur in lu["nutriments"].items():
            nom, unite = NOMS.get(cle, (cle, ""))
            moins_de = "< " if cle in lu.get("inferieur_a", []) else ""
            lignes[f"{nom} ({unite})"] = "non lu" if valeur is None else f"{moins_de}{valeur:g}"
        resultat.caption(f"Valeurs pour {base}")
        resultat.table(lignes)
        for alerte in lu.get("alertes", []):
            st.warning(alerte)
        mesures = lu.get("mesures") or {}
        st.caption(f"{mesures.get('appels_modele', 0)} appel(s) au modèle, {mesures.get('latence_s', 0):.1f} s")
    # Mode dev : les écarts avec le catalogue, les mesures du modèle et la réponse brute
    ui.panneau_dev("Les coulisses de la lecture", {"POST /api/scanner/etiquettes": r},
                   **({"Écarts avec le catalogue": r.donnees.get("ecarts", [])} if r.ok else {}))

ui.pied_de_page()
