"""
Le point d'entrée du front Streamlit de NutriScope (TP 24).

Lancement, depuis ce dossier (src/front), le routeur tournant sur :8100 :

    streamlit run app.py
    GATEWAY_URL=http://autre-hote:8100 streamlit run app.py

On lance depuis src/front pour que Streamlit trouve `.streamlit/config.toml` (le thème du TP 18).

Ce fichier ne dessine presque rien : il construit le menu, puis lance la page choisie.
Le menu est CALCULÉ à chaque clic, d'après le back, jamais écrit en dur :
- « NutriScope » : les fonctionnalités, l'assistant en premier (le module `chat`) ;
- « À venir » : une page par route `planned` de GET /api/modules (écran « pas encore implémenté ») ;
- « Labo » : seulement si GET /api/health dit "labo": "ok" (routeur lancé avec GATEWAY_PROFILS=demo).
On arrête le labo, on recharge : la section disparaît, le reste marche. La modularité se voit.

Le dossier des pages s'appelle `views/` et pas `pages/` : `pages/` est un nom réservé, Streamlit
y basculerait dans l'ancienne navigation automatique et ignorerait `st.navigation`.
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# Les pages sont exécutées comme des scripts : elles doivent trouver `api` et `ui` à côté de ce fichier
DOSSIER = Path(__file__).resolve().parent
if str(DOSSIER) not in sys.path:
    sys.path.insert(0, str(DOSSIER))

import api  # noqa: E402
import ui  # noqa: E402
from generiques import page_a_venir, page_chapitre  # noqa: E402

st.set_page_config(page_title="NutriScope", page_icon="🥗", layout="wide")
ui.styles()


def barre_laterale(sante: dict) -> None:
    with st.sidebar:
        st.markdown("## 🥗 NutriScope")
        if not sante:
            st.error(f"Routeur injoignable : {api.GATEWAY_URL}", icon="🔌")
        else:
            icone = "✅" if sante["status"] == "ok" else "⚠️"
            st.caption(f"{icone} Services : " + " · ".join(
                f"{nom} {'🟢' if etat == 'ok' else '🔴'}" for nom, etat in sante["modules"].items()))
        if st.button("Actualiser l'état", width="stretch"):
            api.sante.clear()
            api.modules.clear()
            api.labo_chapitres.clear()
            st.rerun()


def menu(modules: dict, sante: dict) -> dict:
    sections = {"NutriScope": [
        st.Page("views/assistant.py", title="Poser une question", icon="💬", default=True),
        st.Page("views/produit.py", title="Chercher un produit", icon="🔎"),
        st.Page("views/scanner.py", title="Lire une étiquette", icon="📷"),
    ]}

    a_venir = []
    for nom, module in modules.items():
        for route, note in (module.get("planned") or {}).items():
            chemin = route.split(" ", 1)[1].strip("/").replace("/", "-").replace("{", "").replace("}", "")
            a_venir.append(st.Page(page_a_venir(nom, route, note), title=note.split(" ; ")[0].split(" (")[0],
                                   icon="🚧", url_path=f"a-venir-{nom}-{chemin}"))
    if a_venir:
        sections["À venir"] = a_venir

    if sante.get("modules", {}).get("labo") == "ok":
        sections["Labo : comment ça marche"] = [
            st.Page(page_chapitre(c), title=c["titre"], icon="🧪", url_path=f"labo-{c['id']}")
            for c in api.labo_chapitres()]
    return sections


sante = api.sante()
barre_laterale(sante)
st.navigation(menu(api.modules(), sante)).run()
