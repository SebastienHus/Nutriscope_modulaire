# Module `cadrage` : le cadrage du projet (bloc 1)

La phase 2 du Cahier des TP (TP 2, 5 à 8, jalon J2) : comprendre le besoin, situer le produit sur son
marché, spécifier ce qu'il fait, chiffrer et piloter le projet. Ces documents ne sont pas de la
documentation technique : ils vivent ici, pas dans `docs/`.

Le module lit des fichiers. Il n'exécute rien. Le front les affiche dans la section « Cadrage »
quand le routeur est lancé avec `GATEWAY_PROFILS=demo`.

## Compétences du bloc 1 et preuves

| Compétence | Section | Preuves |
|---|---|---|
| C1.1 Identification des besoins | `documents/besoins/` | parties prenantes (pouvoir / intérêt), 5 personas, trame d'entretien, compte-rendu |
| C2.1 Analyse concurrentielle | `documents/marche/` | benchmark de 5 concurrents, tableau comparatif, SWOT, proposition de valeur, taille du marché |
| C3.1 Spécification fonctionnelle | `documents/specification/` | périmètre, BPMN du parcours actuel et cible, story map, cahier des charges, backlog |
| C4.1 Veille technologique et réglementaire | `documents/veille/` | **à écrire** ; les textes officiels sont dans le module `dossier` |

Le pilotage (`documents/pilotage/` : KPI, ROI, risques, adoption, planning, rituels) et la note de
cadrage complètent le jalon J2.

## Correspondance avec les TP

| TP | Documents |
|---|---|
| 2 Profiling et périmètre | `specification/perimetre.md` |
| 5 Parties prenantes et personas | `besoins/` |
| 6 Opportunité et concurrence | `marche/` |
| 7 KPI, coûts et ROI ; adoption | `pilotage/kpi_roi.*`, `pilotage/hypotheses_kpi_roi.md`, `pilotage/plan_adoption.md` |
| 8 Note de cadrage et backlog | `note_cadrage.md`, `specification/backlog.md`, `pilotage/planning.md`, `pilotage/outillage_rituels.md` |

## Ce qui est où

| Fichier | Rôle |
|---|---|
| `sommaire.toml` | L'ordre du menu, les sections, la compétence de chacune, l'origine de chaque document. |
| `documents/` | Les documents, recopiés tels quels de l'ancien dépôt (voir `PROVENANCE.md`). |
| `PROVENANCE.md` | D'où vient chaque document : commit, auteur, date. |
| `cadrage/lecture.py` | Lit le sommaire, découpe un document en blocs (texte, image). |
| `cadrage/app.py` | Le service : `/sommaire`, `/sections/{section}/documents/{document}`, `/images/{nom}`, `/fichiers/{nom}`. |

Ajouter un document : le déposer dans `documents/`, l'inscrire dans `sommaire.toml`. Le front l'affiche
sans une ligne de code.

## Lancement seul

```bash
uvicorn cadrage.app:app --app-dir src/back/cadrage --port 8106
```

## Limites connues

Les documents sont repris sans retouche. La cohérence entre eux sera revue à part, en particulier
l'écart entre les chiffres du ROI de `pilotage/kpi_roi.md` et ceux de `note_cadrage.md`. Les liens
internes de l'ancien dépôt sont affichés en gras, sans lien.
