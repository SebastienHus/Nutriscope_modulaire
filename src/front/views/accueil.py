"""
L'accueil, d'après l'écran ORDINATEUR du schéma de l'utilisateur, de haut en bas :

    vignettes()     une par mode de l'appli (navigation.MODES, calculée par app.py depuis le routeur) ;
    conversation()  la barre de saisie, puis les bulles alternées de l'assistant `chat`.

Une fonction par zone : l'app mobile de plus tard (FICHE_EVOLUTION_MOBILE.md) reprendra ces
mêmes briques, réparties sur ses écrans. Les écrans téléphone ne se font pas en Streamlit.

L'assistant mis en avant est le module `chat` (le mien, TP 18) :
POST /api/chat/api/chat {"question"} → {"reponse", "outils"}. L'API est sans mémoire : le fil
affiché n'est qu'un historique d'écran (st.session_state), il n'est pas renvoyé au modèle.
"""

import streamlit as st

import navigation
import ui
from passerelle import appeler

ACCUEIL = "Bonjour ! Posez-moi une question sur un produit : Nutri-Score, valeurs nutritionnelles, comparaison…"
AVATARS = {"user": "🧑", "assistant": "🥗"}
PAR_RANGEE = 3


def vignettes() -> None:
    """Une vignette par mode. Un mode « à venir » mène à l'écran « pas encore implémenté »."""
    for debut in range(0, len(navigation.MODES), PAR_RANGEE):
        rangee = navigation.MODES[debut:debut + PAR_RANGEE]
        for colonne, mode in zip(st.columns(PAR_RANGEE), rangee):
            with colonne, st.container(border=True, height=150):
                st.page_link(mode.page, label=f"**{mode.titre}**", icon=mode.icone)
                st.caption(mode.description if mode.pret else f"🚧 À venir : {mode.description}")


def conversation() -> None:
    """La barre de saisie, puis le fil de bulles ; en mode dev, les outils appelés."""
    fil = st.session_state.setdefault("fil_chat", [{"role": "assistant", "texte": ACCUEIL}])

    # Dans un conteneur, st.chat_input reste à sa place (sous les vignettes) au lieu d'aller en bas
    with st.container():
        question = st.chat_input("Ex. : Quel est le Nutri-Score du Nutella ?")
    if question:
        fil.append({"role": "user", "texte": question})
        with st.spinner("L'assistant réfléchit…"):
            r = appeler("POST", "/api/chat/api/chat", json={"question": question})
        fil.append({"role": "assistant", "texte": r.donnees["reponse"] if r.ok else "", "reponse": r})

    for message in fil:
        with st.chat_message(message["role"], avatar=AVATARS[message["role"]]):
            r = message.get("reponse")
            if r is not None and not r.ok:
                ui.afficher_erreur(r)
            else:
                st.write(message["texte"])

    if len(fil) > 1 and st.button("Nouvelle conversation"):
        del st.session_state["fil_chat"]
        st.rerun()

    derniere = next((m["reponse"] for m in reversed(fil) if m.get("reponse") is not None), None)
    if derniere is not None:
        ui.panneau_dev("Dernière réponse de l'assistant", {"POST /api/chat": derniere},
                       **{"Outils appelés": derniere.donnees.get("outils", [])} if derniere.ok else {})


st.title("🥗 NutriScope")
vignettes()
conversation()
ui.pied_de_page()
