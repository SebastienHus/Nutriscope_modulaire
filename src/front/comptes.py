"""
Comptes PROVISOIRES : l'illusion d'une connexion, en attendant un vrai module « comptes » au back.

Pourquoi provisoire : un vrai compte vit en base, côté back, derrière le routeur (connexion,
jeton, rôle vérifié à chaque requête, comme dans le projet Pixel du cours). Ici, rien de tout ça :
les comptes sont lus dans `.streamlit/secrets.toml` (ignoré par git) et la connexion n'existe
que dans la session du navigateur. Elle ne protège donc que l'AFFICHAGE du mode dev, pas
les données : tout ce que montre le mode dev, le routeur le donne à n'importe qui.

Le jour où le back aura ses comptes, seul ce fichier change : `connecter()` appellera
POST /api/comptes/connexion, et le reste du front (est_admin, mode dev) ne bouge pas.

Format de `.streamlit/secrets.toml` (voir secrets.toml.example) :

    [comptes.admin]
    nom = "Admin démo"
    role = "admin"
    mot_de_passe_sha256 = "…"     # python -c "import hashlib; print(hashlib.sha256(b'mon-mot').hexdigest())"
"""

from __future__ import annotations

import hashlib
import hmac

import streamlit as st

CLE = "compte"   # dans st.session_state : {"login", "nom", "role"} ou absent


def _comptes() -> dict:
    try:
        return dict(st.secrets.get("comptes", {}))
    except FileNotFoundError:   # pas de secrets.toml : aucun compte, la connexion est désactivée
        return {}


def disponible() -> bool:
    return bool(_comptes())


def connecter(login: str, mot_de_passe: str) -> bool:
    compte = _comptes().get(login.strip())
    if not compte:
        return False
    empreinte = hashlib.sha256(mot_de_passe.encode()).hexdigest()
    # compare_digest : même durée de comparaison quel que soit le mot de passe tapé
    if not hmac.compare_digest(empreinte, compte["mot_de_passe_sha256"]):
        return False
    st.session_state[CLE] = {"login": login.strip(), "nom": compte.get("nom", login), "role": compte.get("role", "utilisateur")}
    return True


def deconnecter() -> None:
    st.session_state.pop(CLE, None)
    st.session_state.pop("mode_dev", None)


def courant() -> dict | None:
    return st.session_state.get(CLE)


def est_admin() -> bool:
    return (courant() or {}).get("role") == "admin"
