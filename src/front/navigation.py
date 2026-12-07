"""
Le registre des modes de l'appli, rempli par app.py à chaque exécution, lu par l'accueil.

Pourquoi un module à part : l'accueil affiche une vignette par mode et doit pouvoir y
emmener (st.page_link a besoin de l'objet page). Les pages ne peuvent pas importer app.py
(c'est le script principal) : app.py dépose donc ici la liste, avant de lancer la page.
"""

from __future__ import annotations

from dataclasses import dataclass

import streamlit as st


@dataclass
class Mode:
    page: st.Page
    titre: str
    icone: str
    description: str
    pret: bool = True    # False : la vignette mène à l'écran « pas encore implémenté »


MODES: list[Mode] = []
