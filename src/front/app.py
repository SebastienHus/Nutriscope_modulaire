"""
Le point d'entrée du front Streamlit de NutriScope (TP 24).

Lancement, depuis ce dossier (src/front), le routeur tournant sur :8100 :

    streamlit run app.py
    GATEWAY_URL=http://autre-hote:8100 streamlit run app.py

On lance depuis src/front pour que Streamlit trouve `.streamlit/` (le thème du TP 18, les comptes).

Ce fichier ne dessine presque rien : il construit le menu, puis lance la page choisie.
Le menu est CALCULÉ à chaque clic, d'après le back, jamais écrit en dur :
- « NutriScope » : l'accueil (vignettes + assistant `chat`), le produit, l'étiquette ;
- « À venir » : une page par route `planned` de GET /api/modules (écran « pas encore implémenté ») ;
- « Labo » : seulement si GET /api/health dit "labo": "ok" (routeur lancé avec GATEWAY_PROFILS=demo) ;
- « Dossier du projet » : la conformité et la gestion de projet, seulement si "dossier": "ok" (même profil demo) ;
- « Cadrage du projet » : une page par section de GET /api/cadrage/sommaire, si "cadrage": "ok" (même profil).
Chaque mode devient aussi une vignette de l'accueil (navigation.MODES).
On arrête le labo, on recharge : la section et sa vignette disparaissent, le reste marche.

Le dossier des pages s'appelle `views/` et pas `pages/` : `pages/` est un nom réservé, Streamlit
y basculerait dans l'ancienne navigation automatique et ignorerait `st.navigation`.
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# Les pages sont exécutées comme des scripts : elles doivent trouver passerelle, ui… à côté de ce fichier
DOSSIER = Path(__file__).resolve().parent
if str(DOSSIER) not in sys.path:
    sys.path.insert(0, str(DOSSIER))

import comptes  # noqa: E402
import navigation  # noqa: E402
import passerelle  # noqa: E402
import ui  # noqa: E402
from generiques import page_a_venir, page_cadrage, page_chapitre  # noqa: E402

st.set_page_config(page_title="NutriScope", page_icon="🥗", layout="wide")
ui.styles()


def bloc_compte() -> None:
    """Connexion PROVISOIRE (comptes.py) : elle ne sert qu'à montrer le mode dev à un admin."""
    compte = comptes.courant()
    if compte:
        st.markdown(f"👤 **{compte['nom']}** · {compte['role']}")
        if st.button("Se déconnecter", width="stretch"):
            comptes.deconnecter()
            st.rerun()
    elif comptes.disponible():
        with st.popover("Se connecter", width="stretch"):
            with st.form("connexion", border=False):
                login = st.text_input("Identifiant")
                mot_de_passe = st.text_input("Mot de passe", type="password")
                if st.form_submit_button("Connexion"):
                    if comptes.connecter(login, mot_de_passe):
                        st.rerun()
                    st.error("Identifiant ou mot de passe incorrect.")


def barre_laterale(sante: dict) -> None:
    with st.sidebar:
        st.markdown("## 🥗 NutriScope")
        bloc_compte()
        st.divider()
        if not sante:
            st.error(f"Routeur injoignable : {passerelle.GATEWAY_URL}", icon="🔌")
        else:
            icone = "✅" if sante["status"] == "ok" else "⚠️"
            st.caption(f"{icone} Services : " + " · ".join(
                f"{nom} {'🟢' if etat == 'ok' else '🔴'}" for nom, etat in sante["modules"].items()))
        if st.button("Actualiser l'état", width="stretch"):
            passerelle.sante.clear()
            passerelle.modules.clear()
            passerelle.labo_chapitres.clear()
            passerelle.cadrage_sommaire.clear()
            st.rerun()


def menu(modules: dict, sante: dict) -> dict:
    accueil = st.Page("views/accueil.py", title="Accueil", icon="🏠", default=True)
    produit = st.Page("views/produit.py", title="Chercher un produit", icon="🔎")
    scanner = st.Page("views/scanner.py", title="Lire une étiquette", icon="📷")
    sections = {"NutriScope": [accueil, produit, scanner]}
    modes = [navigation.Mode(produit, "Chercher un produit", "🔎", "Par nom ou code-barres : la lettre, "
                             "pourquoi, et mieux noté"),
             navigation.Mode(scanner, "Lire une étiquette", "📷", "Une photo du tableau nutritionnel")]

    a_venir = []
    for nom, module in modules.items():
        for route, note in (module.get("planned") or {}).items():
            chemin = route.split(" ", 1)[1].strip("/").replace("/", "-").replace("{", "").replace("}", "")
            titre = note.split(" ; ")[0].split(" (")[0]
            page = st.Page(page_a_venir(nom, route, note), title=titre, icon="🚧", url_path=f"a-venir-{nom}-{chemin}")
            a_venir.append(page)
            # Une route qui est déjà servie ailleurs (« en attendant par … ») n'est pas un mode à part
            if "en attendant" not in note:
                modes.append(navigation.Mode(page, titre, "🚧", f"module {nom}", pret=False))
    if a_venir:
        sections["À venir"] = a_venir

    if sante.get("modules", {}).get("labo") == "ok":
        chapitres = [st.Page(page_chapitre(c), title=c["titre"], icon="🧪", url_path=f"labo-{c['id']}")
                     for c in passerelle.labo_chapitres()]
        if chapitres:
            sections["Labo : comment ça marche"] = chapitres
            modes.append(navigation.Mode(chapitres[0], "Labo : comment ça marche", "🧪",
                                         f"{len(chapitres)} chapitres : ce que les notebooks ont trouvé"))

    if sante.get("modules", {}).get("dossier") == "ok":
        conformite = st.Page("views/conformite.py", title="Conformité", icon="🛡️", url_path="conformite")
        projet = st.Page("views/projet.py", title="Gestion de projet", icon="📅", url_path="gestion-projet")
        sections["Dossier du projet"] = [conformite, projet]
        modes.append(navigation.Mode(conformite, "Conformité", "🛡️",
                                     "RGPD et AI Act : chaque module, ses règles, ses preuves"))
        modes.append(navigation.Mode(projet, "Gestion de projet", "📅",
                                     "PERT, Gantt et Kanban : le projet fait seul, puis en équipe"))

    if sante.get("modules", {}).get("cadrage") == "ok":
        pages = [st.Page(page_cadrage(s), title=s["titre"], icon=s.get("icone") or "📄", url_path=f"cadrage-{s['id']}")
                 for s in passerelle.cadrage_sommaire()]
        if pages:
            sections["Cadrage du projet"] = pages
            modes.append(navigation.Mode(pages[0], "Cadrage du projet", "🧭",
                                         "Besoin, marché, spécification, pilotage : le bloc 1"))

    navigation.MODES[:] = modes
    return sections


sante = passerelle.sante()
barre_laterale(sante)
st.navigation(menu(passerelle.modules(), sante)).run()
# Le petit bouton en bas de chaque page (schéma) : visible pour un admin seulement
ui.bouton_dev()
