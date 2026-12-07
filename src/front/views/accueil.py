"""
L'accueil, d'après le schéma de l'utilisateur :

    ordinateur : les vignettes des modes, puis la barre de saisie, puis la conversation ;
    téléphone  : les mêmes vignettes, sur deux colonnes (CSS de ui.py).

Les vignettes ne sont pas écrites ici : une par mode que app.py a trouvé chez le routeur
(navigation.MODES). Un mode « à venir » est grisé et mène à l'écran « pas encore implémenté ».

La conversation, c'est l'assistant mis en avant, le module `chat` (le mien, TP 18) :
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

st.title("🥗 NutriScope")

# --- Les vignettes : une par mode ----------------------------------------------------------
for debut in range(0, len(navigation.MODES), PAR_RANGEE):
    rangee = navigation.MODES[debut:debut + PAR_RANGEE]
    for colonne, mode in zip(st.columns(PAR_RANGEE), rangee):
        with colonne:
            st.markdown(ui.MARQUE_DEUX_COLONNES, unsafe_allow_html=True)
            with st.container(border=True, height=150):
                st.page_link(mode.page, label=f"**{mode.titre}**", icon=mode.icone)
                st.caption(mode.description if mode.pret else f"🚧 À venir : {mode.description}")

# --- La barre de saisie, puis la conversation ----------------------------------------------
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

# Mode dev : les outils appelés et les chiffres qu'ils ont rendus, pour la dernière réponse
derniere = next((m["reponse"] for m in reversed(fil) if m.get("reponse") is not None), None)
if derniere is not None:
    ui.panneau_dev("Dernière réponse de l'assistant", {"POST /api/chat": derniere},
                   **{"Outils appelés": derniere.donnees.get("outils", [])} if derniere.ok else {})

ui.pied_de_page()
