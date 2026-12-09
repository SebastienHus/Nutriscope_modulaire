"""
Lire les documents du cadrage (phase 2 du Cahier des TP : TP 2, 5 à 8, jalon J2) et les rendre
sous UNE forme, que le front affiche sans cas particulier.

Le module n'exécute rien : il lit `sommaire.toml` et les fichiers de `documents/`.

Un document devient une liste de blocs :
- {"type": "texte", "md": ...}   du Markdown, prêt pour st.markdown ;
- {"type": "image", "nom": ..., "legende": ...}   une image de documents/img/, servie par /images/{nom}.

Les documents ont été écrits dans l'ancien dépôt, avec ses chemins : une image est retrouvée par son
nom de fichier dans documents/img/, un lien vers un autre document devient du texte en gras.
Les liens web (http…) restent des liens.
"""

import re
import tomllib
from pathlib import Path

CADRAGE_DIR = Path(__file__).resolve().parents[1]  # src/back/cadrage
SOMMAIRE = CADRAGE_DIR / "sommaire.toml"
DOCUMENTS = CADRAGE_DIR / "documents"

IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")
LIEN_LOCAL = re.compile(r"(?<!!)\[([^\]]+)\]\((?!https?://|#)([^)\s]+)\)")


class Introuvable(Exception):
    """Section, document, image ou fichier absents du sommaire."""


class Cadrage:
    def __init__(self, sommaire: Path = SOMMAIRE, documents: Path = DOCUMENTS):
        self.documents = Path(documents)
        self._sections = tomllib.loads(Path(sommaire).read_text(encoding="utf-8"))["section"]

    def sommaire(self) -> list[dict]:
        """Le menu : les sections, leurs documents et leurs fichiers à télécharger."""
        return [{
            "id": s["id"], "titre": s["titre"], "icone": s.get("icone"), "competence": s.get("competence"),
            "tp": s.get("tp", []), "resume": s.get("resume"),
            "documents": [{"id": d["id"], "titre": d["titre"], "origine": d.get("origine"),
                           "disponible": (self.documents / d["fichier"]).is_file()}
                          for d in s.get("document", [])],
            "fichiers": [{"nom": Path(f["fichier"]).name, "titre": f["titre"],
                          "disponible": (self.documents / f["fichier"]).is_file()}
                         for f in s.get("fichier", [])],
        } for s in self._sections]

    def document(self, section_id: str, document_id: str) -> dict:
        section = self._section(section_id)
        doc = next((d for d in section.get("document", []) if d["id"] == document_id), None)
        if doc is None:
            raise Introuvable(f"Document inconnu : {section_id}/{document_id}")
        chemin = self.documents / doc["fichier"]
        if not chemin.is_file():
            raise Introuvable(f"Fichier absent : {doc['fichier']}")
        texte = chemin.read_text(encoding="utf-8")
        if chemin.suffix == ".txt":
            # Un brouillon en texte brut : chaque retour à la ligne compte
            texte = "  \n".join(texte.splitlines())
        return {"section": section_id, "document": document_id, "titre": doc["titre"],
                "origine": doc.get("origine"), "fichier": doc["fichier"], "blocs": self.blocs(texte)}

    def blocs(self, texte: str) -> list[dict]:
        blocs: list[dict] = []
        debut = 0
        for m in IMAGE.finditer(texte):
            self._texte(blocs, texte[debut:m.start()])
            nom = Path(m.group(2)).name
            if (self.documents / "img" / nom).is_file():
                legende = m.group(1) if m.group(1).lower() not in ("", "image") else None
                blocs.append({"type": "image", "nom": nom, "legende": legende})
            debut = m.end()
        self._texte(blocs, texte[debut:])
        return blocs

    def image(self, nom: str) -> Path:
        return self._sous(self.documents / "img", nom)

    def fichier(self, nom: str) -> Path:
        for section in self._sections:
            for f in section.get("fichier", []):
                if Path(f["fichier"]).name == nom:
                    return self._sous(self.documents, f["fichier"])
        raise Introuvable(f"Fichier inconnu : {nom}")

    def _texte(self, blocs: list[dict], md: str) -> None:
        md = LIEN_LOCAL.sub(r"**\1**", md).strip()
        if md:
            blocs.append({"type": "texte", "md": md})

    def _section(self, section_id: str) -> dict:
        section = next((s for s in self._sections if s["id"] == section_id), None)
        if section is None:
            raise Introuvable(f"Section inconnue : {section_id}")
        return section

    def _sous(self, dossier: Path, relatif: str) -> Path:
        """Un chemin qui reste dans `dossier` (pas de ../), et qui existe."""
        chemin = (dossier / relatif).resolve()
        if not chemin.is_relative_to(dossier.resolve()) or not chemin.is_file():
            raise Introuvable(f"Introuvable : {relatif}")
        return chemin
