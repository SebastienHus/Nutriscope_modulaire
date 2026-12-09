# Provenance des documents

Tous les documents viennent du dépôt d'équipe `Nutriscope_team_delegue`.

- **Version finale** : l'état de `docs/cadrage/` après le commit `a57b332`
  (« refactor(tp8): note de cadrage », 27/09/2026), puis « docs(tp8): cadrage nettoye ».
  Ces deux commits regroupent le travail des deux membres de l'équipe, Sébastien Hus et
  Nicolas Cusumano, sous un seul auteur.
- **Récupérés** : des documents supprimés par ce regroupement, repris dans leur dernière
  version (`a57b332^`).

## Version finale (collectif)

| Document ici | Chemin d'origine |
|---|---|
| `note_cadrage.md` | `docs/cadrage/note_cadrage_synthetique.md` |
| `besoins/parties_prenantes_personas.md` | `docs/cadrage/parties/parties_et_personae.md` |
| `besoins/entretien/compte_rendu.md` | `docs/cadrage/annexes/recap_entretien.md` |
| `marche/benchmark.md` | `docs/cadrage/parties/benchmark.md` |
| `marche/synthese_strategique.md` | `docs/cadrage/parties/synthese_strategique_nutriscope.md` |
| `specification/perimetre.md` | `docs/cadrage/parties/perimetre.md` |
| `specification/processus.md` | `docs/cadrage/parties/processus.md` |
| `pilotage/kpi_roi.md`, `pilotage/kpi_roi.xlsx` | `docs/cadrage/parties/kpi_roi.md`, `docs/cadrage/annexes/kpi_roi.xlsx` |
| `pilotage/hypotheses_kpi_roi.md` | `docs/cadrage/annexes/note_hypotheses_kpi_roi.md` |
| `pilotage/risques.md` | `docs/cadrage/parties/opportunite.md` |
| `pilotage/faisabilites.md` | `docs/cadrage/parties/faisabilites.md` |
| `pilotage/plan_adoption.md` | `docs/cadrage/parties/plan_adoption.md` |
| `pilotage/planning.md` | `docs/cadrage/parties/planning.md` |
| `pilotage/outillage_rituels.md` | `docs/cadrage/parties/outillage_rituels.md` |
| `annexes/donnees.md` | `docs/cadrage/annexes/donnees.md` |
| `annexes/trajectoire_36_mois.csv` | `docs/cadrage/annexes/trajectoire_36_mois_mensuelle_saisonniere_nutriscope.csv` |
| `annexes/cartographie_organisation.md` | `docs/cartographie_organisation.md` |
| `annexes/arbre_indicateurs.html` | `docs/ressources/arbre_indicateurs_nutriscope_2.html` |
| `img/*` (bpmn, matrice-risques, personae, story_map, swot) | `docs/cadrage/img/` |

## Récupérés dans l'historique (perso)

| Document ici | Chemin d'origine | Écrit par (commits) |
|---|---|---|
| `besoins/entretien/trame.txt` | `docs/tp5/cadrage/question_entretient_proposition.txt` | Sébastien, `0dd1b02` (07/09), revu par Nicolas `8a9a9a5` |
| `marche/recherche.txt` | `docs/tp6/piste_recherche.txt` | Sébastien, `e1ee300` (09/09) |
| `specification/cahier_des_charges.md` | `docs/tp5/cadrage/cahier_des_charges.md` | Sébastien, `ea9e06e` (10/09), revu par Nicolas `5fa34d6` |
| `specification/backlog.md` | `docs/tp8/backlog_produit_tp8.md` | Sébastien, `e13885b` puis `50d4999` (17/09) |
| `pilotage/presentation_j2.md` | `docs/tp8/presentation_10min_tp8.md` | Sébastien, `e13885b` puis `50d4999` (17/09) |
| `img/parcours_actuel_brouillon.png`, `img/parcours_cible_brouillon.png` | `docs/tp5/img/mermaid-diagram*.png` | Sébastien, `b85c895` (08/09) |

## Premières versions rédigées par Sébastien

L'historique garde aussi les premières versions des documents finaux, écrites par Sébastien
avant le regroupement : `processus.md` (`b85c895`, 08/09), `donnees.md` (`2fc76ed`, 08/09),
`synthese_strategique_nutriscope.md` (`cf882cf`, 08/09), `benchmark.md` (`e1ee300`, 09/09),
`opportunite.md` et la matrice des risques (`a7502cc`, `df32378`, 09/09), `kpi_roi.md` et
son tableur (`e537083`, 15/09), la note de cadrage du TP 8 (`e13885b`, 17/09).

Pour les retrouver : `git log --all --author=sebastien -- docs/` dans `Nutriscope_team_delegue`.
