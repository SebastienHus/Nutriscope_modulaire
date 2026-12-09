"""
Les pages fabriquées d'après les réponses du back, sans liste écrite en dur dans le front.

- `page_chapitre(chapitre)` : une page Labo par chapitre de GET /api/labo/chapitres
  (FICHE_MODULE_LABO.md, section 6.3). Ajouter un chapitre au catalogue du labo ajoute une
  page ici, sans une ligne de front.
- `page_a_venir(module, route, note)` : une page par route « planned » de GET /api/modules.
  La page appelle vraiment la route : tant qu'elle répond 501, on affiche « pas encore
  implémenté » ; le jour où elle répond, la page montre sa réponse brute, sans attendre le front.
"""

from __future__ import annotations

import streamlit as st

import ui
from passerelle import appeler, cadrage_document, cadrage_fichier, cadrage_image, labo_etape, labo_figure


def formater(valeur, format_: str | None) -> str:
    """Un chiffre clé du labo, lisible : 0.714 au format « pourcent » → « 71,4 % »."""
    if valeur is None:
        return "—"
    if format_ == "pourcent":
        return f"{valeur * 100:.1f} %".replace(".", ",")
    if format_ == "decimal":
        return f"{valeur:.3f}".replace(".", ",")
    if format_ == "entier":
        return f"{int(valeur):,}".replace(",", " ")
    if format_ == "secondes":
        return f"{valeur:.1f} s".replace(".", ",")
    if format_ == "oui_non":
        return "oui" if valeur else "non"
    return str(valeur)


def page_chapitre(chapitre: dict):
    def page() -> None:
        st.title(chapitre["question"])
        st.caption(f"{chapitre['titre']} · TP {chapitre['tp']}")

        etapes = chapitre["etapes"]
        if len(etapes) > 1:
            # Dans l'ordre des notebooks : on fait glisser pour raconter la progression
            titres = [e["titre"] for e in etapes]
            # On ouvre sur l'étape « mesure » quand elle existe (la plus parlante), sinon sur la première
            depart = next((e["titre"] for e in etapes if e["id"] == "mesure"), titres[0])
            titre = st.select_slider("Étape", options=titres, value=depart)
            etape = etapes[titres.index(titre)]
        else:
            etape = etapes[0]

        if not etape["disponible"]:
            st.info(f"Pas encore calculé : il faut exécuter le notebook de cette étape.")
            return
        r = labo_etape(chapitre["id"], etape["id"])
        if not r.ok:
            ui.afficher_erreur(r)
            return
        s = r.donnees

        st.subheader(s["titre"])
        if s.get("objectif"):
            st.write(s["objectif"])

        # 1. La réponse en trois chiffres au plus ; le jargon reste dans l'aide
        chiffres = s["chiffres_cles"][:3]
        if chiffres:
            for colonne, c in zip(st.columns(len(chiffres)), chiffres):
                colonne.metric(c["nom"], formater(c["valeur"], c.get("format")), help=c.get("aide"))

        # 2. Une figure, ou le premier tableau en barres
        if s["figures"]:
            for f in s["figures"]:
                image = labo_figure(chapitre["id"], f["n"])
                if image:
                    st.image(image, caption=f["titre"])
        elif s["tableaux"]:
            t = s["tableaux"][0]
            st.markdown(f"**{t['nom']}**")
            st.bar_chart(t["lignes"], color=ui.VERT)

        # 3. Comment on l'a fait
        if s["choix"]:
            st.markdown("#### Comment on l'a fait")
            for c in s["choix"]:
                with st.expander(c["choix"]):
                    st.write(c["pourquoi"])
                    if c.get("preuve"):
                        st.success(f"Preuve : {c['preuve']}")

        # 4. Les limites : les montrer est voulu
        if s["attention"]:
            st.markdown("#### Ce qui ne marche pas encore")
            for a in s["attention"]:
                st.warning(a)

        # 5. Pour aller plus loin
        with st.expander("Pour aller plus loin"):
            st.caption(f"Notebook : {s.get('notebook') or '—'} · origine : {s['origine']}")
            if s.get("texte_md"):
                st.markdown(s["texte_md"])
            st.json(s["brut"], expanded=False)
        ui.latence(r)

    return page


ORIGINES = {"perso": "brouillon de Sébastien, récupéré", "collectif": "version finale de l'équipe"}


def page_cadrage(section: dict):
    """Une page par section de GET /api/cadrage/sommaire : ses documents en onglets, ses fichiers à télécharger."""
    def page() -> None:
        st.title(f"{section.get('icone') or ''} {section['titre']}".strip())
        details = [f"Compétence {section['competence']}"] if section.get("competence") else []
        if section.get("tp"):
            details.append("TP " + ", ".join(str(t) for t in section["tp"]))
        if details:
            st.caption(" · ".join(details))
        if section.get("resume"):
            st.write(section["resume"])

        for f in section["fichiers"]:
            contenu = cadrage_fichier(f["nom"]) if f["disponible"] else None
            if contenu:
                st.download_button(f"⬇️ {f['titre']}", contenu, file_name=f["nom"], key=f"cadrage-{f['nom']}")

        documents = section["documents"]
        if not documents:
            return
        for onglet, doc in zip(st.tabs([d["titre"] for d in documents]), documents):
            with onglet:
                if not doc["disponible"]:
                    st.info("Pas encore écrit.")
                    continue
                r = cadrage_document(section["id"], doc["id"])
                if not r.ok:
                    ui.afficher_erreur(r)
                    continue
                if doc.get("origine") in ORIGINES:
                    st.caption(f"Origine : {ORIGINES[doc['origine']]} · {r.donnees['fichier']}")
                for bloc in r.donnees["blocs"]:
                    if bloc["type"] == "image":
                        image = cadrage_image(bloc["nom"])
                        if image:
                            st.image(image, caption=bloc.get("legende"))
                    else:
                        st.markdown(bloc["md"])

    return page


def page_a_venir(module: str, route: str, note: str):
    def page() -> None:
        methode, _, chemin = route.partition(" ")
        st.title(note.split(" ; ")[0])
        st.caption(f"Module « {module} » · {route}")
        # Un gabarit {code} ne peut pas être appelé tel quel : on demande la valeur
        if "{" in chemin:
            st.info(f"🚧 **Pas encore implémenté.** {note}")
            return
        r = appeler(methode, f"/api/{module}{chemin}")
        if r.ok:
            ui.bandeau_partiel(r)
            st.json(r.donnees)
        else:
            ui.afficher_erreur(r)

    return page
