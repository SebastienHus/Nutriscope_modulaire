"""
Les briques d'affichage communes : couleurs du TP 18, écrans d'état, badge Nutri-Score.

Les couleurs de fond, de texte et la couleur principale sont dans `.streamlit/config.toml`
(le thème). Ce que le thème ne sait pas faire est ici, en CSS : la bulle orange de
l'utilisateur et la bulle vert clair de l'assistant, comme sur la page de chat du TP 18.
"""

from __future__ import annotations

import streamlit as st

import comptes
from passerelle import Reponse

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
.ns-gros {{ font-size: 3.2rem; padding: .4rem 1.2rem; }}
/* Sur téléphone, Streamlit empile les colonnes une par une. Pour les vignettes et la fiche
   (lettre | alternative), on garde deux colonnes côte à côte, comme sur le schéma mobile. */
@media (max-width: 640px) {{
  [data-testid="stHorizontalBlock"]:has(.ns-deux-colonnes) {{ flex-wrap: wrap; gap: .5rem; }}
  [data-testid="stHorizontalBlock"]:has(.ns-deux-colonnes) > [data-testid="stColumn"] {{
    flex: 1 1 calc(50% - .5rem) !important; min-width: calc(50% - .5rem) !important; }}
}}
</style>"""

# À poser dans une colonne pour que la règle CSS « deux colonnes sur téléphone » s'applique à sa rangée
MARQUE_DEUX_COLONNES = '<span class="ns-deux-colonnes"></span>'


def styles() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


# --- Mode dev : réservé à un compte admin (comptes.py, provisoire) ---------------------------

def mode_dev() -> bool:
    return comptes.est_admin() and st.session_state.get("mode_dev", False)


def bouton_dev() -> None:
    """Le petit bouton en bas de chaque page (schéma). Invisible pour qui n'est pas admin."""
    # Un bouton qui retourne une clé simple, pas un st.toggle : l'état d'un widget est oublié dès
    # qu'une page s'arrête avant de le dessiner ; une clé posée à la main, elle, reste.
    if comptes.est_admin():
        actif = st.session_state.get("mode_dev", False)
        st.button(f"🛠 Mode dev : {'activé' if actif else 'désactivé'}", key="bouton_dev",
                  type="primary" if actif else "secondary",
                  help="Les coulisses de la réponse : module, latence, autres candidats, JSON brut",
                  on_click=lambda: st.session_state.update(mode_dev=not actif))


def panneau_dev(titre: str, reponses: dict[str, Reponse] | None = None, **autres) -> None:
    """Ce qu'il y a derrière l'écran : pour chaque réponse, le module, la latence et le JSON brut ;
    plus ce que la page veut montrer en plus (autres candidats, outils appelés…)."""
    if not mode_dev():
        return
    with st.expander(f"🛠 {titre}", expanded=True):
        for nom, r in (reponses or {}).items():
            st.caption(f"{nom} : HTTP {r.statut} · module {r.module or '—'} · "
                       f"{'—' if r.latence_ms is None else f'{r.latence_ms:.0f} ms'}"
                       + (f" · partiel : {r.partiel}" if r.partiel else ""))
        for nom, valeur in autres.items():
            st.markdown(f"**{nom}**")
            st.json(valeur, expanded=False)
        for nom, r in (reponses or {}).items():
            if r.donnees is not None and not isinstance(r.donnees, bytes):
                st.markdown(f"**JSON brut : {nom}**")
                st.json(r.donnees, expanded=False)


def badge_nutriscore(lettre: str | None, gros: bool = False) -> str:
    """HTML d'un badge coloré, ou un « ? » gris si le Nutri-Score n'est pas calculé."""
    classe = "ns-badge ns-gros" if gros else "ns-badge"
    if not lettre or lettre.upper() not in NUTRISCORE:
        return f'<span class="{classe}" style="background:#eee;color:{GRIS}">?</span>'
    fond, texte = NUTRISCORE[lettre.upper()]
    return f'<span class="{classe}" style="background:{fond};color:{texte}">{lettre.upper()}</span>'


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
