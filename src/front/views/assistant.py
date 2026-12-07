"""
Page « Poser une question » : l'assistant mis en avant, le module `chat` (le mien, TP 18).

Route : POST /api/chat/api/chat {"question"} → {"reponse", "outils"}.
L'API est sans mémoire : chaque question est indépendante. Le fil affiché ici n'est qu'un
historique d'écran, gardé dans st.session_state, il n'est pas renvoyé au modèle.
"""

import streamlit as st

import ui
from api import appeler

ACCUEIL = "Bonjour ! Posez-moi une question sur un produit : Nutri-Score, valeurs nutritionnelles, comparaison…"
AVATARS = {"user": "🧑", "assistant": "🥗"}

st.title("🥗 Votre assistant alimentation")

fil = st.session_state.setdefault("fil_chat", [{"role": "assistant", "texte": ACCUEIL}])

for message in fil:
    with st.chat_message(message["role"], avatar=AVATARS[message["role"]]):
        if message.get("erreur"):
            ui.afficher_erreur(message["erreur"])
        else:
            st.write(message["texte"])
        if message.get("outils"):
            with st.expander("D'où viennent les chiffres"):
                st.json(message["outils"], expanded=False)

question = st.chat_input("Ex. : Quel est le Nutri-Score du Nutella ?")
if question:
    fil.append({"role": "user", "texte": question})
    with st.chat_message("user", avatar=AVATARS["user"]):
        st.write(question)

    with st.chat_message("assistant", avatar=AVATARS["assistant"]):
        with st.spinner("L'assistant réfléchit…"):
            r = appeler("POST", "/api/chat/api/chat", json={"question": question})
    if r.ok:
        fil.append({"role": "assistant", "texte": r.donnees["reponse"], "outils": r.donnees.get("outils")})
    else:
        fil.append({"role": "assistant", "texte": "", "erreur": r})
    st.rerun()

if len(fil) > 1 and st.button("Nouvelle conversation"):
    del st.session_state["fil_chat"]
    st.rerun()

ui.pied_de_page()
