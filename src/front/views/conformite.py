"""
Page « Conformité » : la carte du module `dossier` (RGPD, AI Act, licences), affichée telle quelle.

Route : GET /api/dossier/carte, une page HTML autonome (schéma cliquable, textes officiels, fiches
de mesure). Le front ne la redessine pas : il l'affiche dans un cadre, comme le ferait un navigateur.

Un admin peut relancer la vérification des preuves (POST /api/dossier/verification). Le module ne
l'accepte que sur la machine de développement (DOSSIER_VERIFICATION=1) : ailleurs, il répond 403
et on affiche pourquoi.
"""

import streamlit as st
import streamlit.components.v1 as components

import comptes
import ui
from passerelle import appeler

st.title("🛡️ Conformité")
st.caption("Chaque composant du projet face au RGPD, à l'AI Act et aux licences : ce qui est en place, "
           "ce qui le prouve, et le texte officiel d'où vient chaque règle.")

if comptes.est_admin():
    etat = appeler("GET", "/api/dossier/verification")
    gauche, droite = st.columns([3, 1])
    if etat.ok and etat.donnees["en_cours"]:
        gauche.info("Vérification des preuves en cours : les tests cités sont rejoués.", icon="⏳")
        if droite.button("Actualiser", width="stretch"):
            st.rerun()
    else:
        if etat.ok and etat.donnees.get("erreur"):
            gauche.error(f"La dernière vérification a échoué : {etat.donnees['erreur']}")
        if droite.button("Revérifier les preuves", width="stretch",
                         help="Relance les tests cités par les fiches de mesure, la fraîcheur des fichiers et les sondes"):
            r = appeler("POST", "/api/dossier/verification")
            if r.ok:
                st.rerun()
            else:
                ui.afficher_erreur(r)

carte = appeler("GET", "/api/dossier/carte")
if not carte.ok:
    ui.afficher_erreur(carte)
else:
    html = carte.donnees.decode("utf-8") if isinstance(carte.donnees, bytes) else str(carte.donnees)
    components.html(html, height=2300, scrolling=True)

ui.pied_de_page()
