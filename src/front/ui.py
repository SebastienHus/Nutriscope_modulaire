"""
Les briques d'affichage communes : couleurs du TP 18, écrans d'état, badge Nutri-Score.

Les couleurs de fond, de texte et la couleur principale sont dans `.streamlit/config.toml`
(le thème). Ce que le thème ne sait pas faire est ici, en CSS : la bulle orange de
l'utilisateur et la bulle vert clair de l'assistant, comme sur la page de chat du TP 18.
"""

from __future__ import annotations

import streamlit as st

from api import Reponse

# Palette de la page de chat du TP 18 (src/nutriscope/web/index.html)
VERT = "#2e7d32"
VERT_FONCE = "#1b5e20"
VERT_CLAIR = "#e8f5e9"
BORDURE_VERTE = "#c8e6c9"
ORANGE = "#f57c00"
GRIS = "#8a8a8a"

# Couleurs officielles du Nutri-Score ; la lettre est toujours écrite (jamais la couleur seule : RGAA)
NUTRISCORE = {
    "A": ("#038141", "white"), "B": ("#85bb2f", "black"), "C": ("#fecb02", "black"),
    "D": ("#ee8100", "black"), "E": ("#e63e11", "white"),
}

CSS = f"""<style>
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{
  background: {ORANGE}; color: white; border-radius: 1rem 1rem .25rem 1rem; }}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) * {{ color: white; }}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) {{
  background: {VERT_CLAIR}; border: 1px solid {BORDURE_VERTE}; border-radius: 1rem 1rem 1rem .25rem; }}
.stButton button:hover, .stFormSubmitButton button:hover {{ background: {VERT_FONCE}; color: white; }}
.ns-badge {{ display: inline-block; min-width: 2.2rem; padding: .25rem .6rem; border-radius: .5rem;
  font-weight: 700; font-size: 1.4rem; text-align: center; }}
.ns-pied {{ text-align: center; font-size: .75rem; color: {GRIS}; margin-top: 2rem; }}
</style>"""


def styles() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def badge_nutriscore(lettre: str | None) -> str:
    """HTML d'un badge coloré, ou un tiret gris si le Nutri-Score n'est pas calculé."""
    if not lettre or lettre.upper() not in NUTRISCORE:
        return f'<span class="ns-badge" style="background:#eee;color:{GRIS}">?</span>'
    fond, texte = NUTRISCORE[lettre.upper()]
    return f'<span class="ns-badge" style="background:{fond};color:{texte}">{lettre.upper()}</span>'


def afficher_erreur(r: Reponse) -> None:
    """L'écran à montrer quand `r` n'est pas un succès. Une seule fonction pour tout le front."""
    if r.pas_encore:
        # Le routeur écrit souvent déjà « Pas encore implémenté : … » : on ne le répète pas
        titre = "" if r.detail.lower().startswith("pas encore") else "**Pas encore implémenté.** "
        st.info(f"🚧 {titre}{r.detail}")
    elif r.code in ("unavailable", "timeout", "unreachable"):
        qui = f" ({r.module})" if r.module else ""
        st.warning(f"Service momentanément indisponible{qui} : {r.detail}", icon="🔌")
    else:
        st.error(r.detail)


def bandeau_partiel(r: Reponse) -> None:
    if r.partiel:
        st.warning(f"**Partiellement implémenté.** {r.partiel}", icon="🧩")


def latence(r: Reponse) -> None:
    if r.latence_ms is not None:
        st.caption(f"Réponse de « {r.module} » en {r.latence_ms:.0f} ms")


def pied_de_page() -> None:
    st.markdown('<div class="ns-pied">Données issues d\'Open Food Facts — licence ODbL</div>',
                unsafe_allow_html=True)


def nombre(valeur, unite: str = "") -> str:
    """Une valeur absente reste absente : « non renseigné », jamais 0."""
    if valeur is None:
        return "non renseigné"
    return f"{valeur:g} {unite}".strip()
