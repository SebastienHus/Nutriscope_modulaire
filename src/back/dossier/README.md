# Module `dossier` : la conformité du projet (RGPD, AI Act, licences)

Pour chaque composant de l'architecture : les règles qui le concernent, ce qui est en place, et
la preuve vérifiée. Chaque règle renvoie au passage officiel dont elle est tirée ; chaque coche
verte renvoie à sa fiche de mesure.

Le module lit des fichiers. Il n'exécute rien, sauf la relance de la vérification, qui est
désactivée par défaut.

## Ce qui est où

| Fichier | Qui l'écrit | Rôle |
|---|---|---|
| `sources/officiel/rgpd.json`, `aiact.json`, `loi78.json`, `rgaa.json` | `python -m dossier.textes importer` | Texte officiel complet, découpé par article, paragraphe et point. Ne pas modifier à la main. |
| `sources/clair/<texte>/art-NNN.md` | nous | Un point du référentiel en langage courant : « En une phrase », « En clair », « Pour NutriScope ». Statut `a_relire` ou `relu`. Un test exige une explication pour chaque article d'où vient une règle. |
| `sources/clair/<texte>/presentation.md` | nous | Le texte présenté en quelques lignes : ce que c'est, à qui il s'applique, ce qu'il change pour nous. |
| `regles.toml` | nous | Les règles : passages sources, faits qui les rendent applicables, preuve attendue. |
| `carte.toml` | nous | Le schéma de l'architecture, les faits des composants qui ne sont pas des modules, et les parcours de l'utilisateur (`[[parcours]]` : par quels blocs passe chaque demande). |
| `projet.toml` | nous | Le plan du projet : tâches, durées estimées, dépendances, rôles. `dossier/projet.py` en tire le chemin critique et deux plannings (seul, en équipe), servis par `GET /projet` à la page « Gestion de projet » du front. |
| `src/back/<module>/conformite.toml` | nous | Les faits du module et ses constats (« à faire », « non respecté »). |
| `src/back/<module>/docs/conformite/MES-*.md` | nous | Les fiches de mesure : la seule façon d'obtenir une coche verte. |
| `.verification/rapport.json` | `python -m dossier.verifier` | Résultats des tests cités, fraîcheur des preuves, sondes. Jamais dans git. |

## Les commandes

Depuis `src/back/dossier` :

```bash
python -m dossier.textes importer    # récupère les textes (ou : importer loi78 rgaa, pour quelques-uns)
python -m dossier.verifier           # rejoue les preuves : tests cités, git, sondes
uvicorn dossier.app:app --port 8105  # le service seul ; DOSSIER_VERIFICATION=1 pour autoriser la relance
```

Via le routeur, le module est chargé avec `GATEWAY_PROFILS=demo`, comme le labo. Le front affiche
alors la page « Conformité ».

## Passer une règle au vert

1. Écrire la fiche `src/back/<module>/docs/conformite/MES-NNN-nom.md` (modèle : `MES-001` dans `assistant`).
   L'en-tête déclare la règle, les composants concernés et les preuves (`test`, `sonde`, `adr`, `doc`,
   `capture`, `code`). Le corps : le risque, ce qu'on a mis en place, ce qui manque, ce que ça ne couvre pas.
2. Lancer `python -m dossier.verifier`.

La coche ne tient que si les preuves tiennent :
- un test cité en échec ou introuvable fait **retomber** la coche ;
- un fichier de preuve modifié après `valide_le` passe **à revérifier** ;
- une sonde en échec l'emporte sur toute déclaration ;
- une preuve faite seulement de code est affichée comme **faible**.

## Les textes

La page a deux vues. « Carte de conformité » : le schéma et les règles de chaque composant.
« Textes officiels » : un onglet par texte, à lire **en clair** (les points qui nous concernent,
expliqués pour tout le monde) ou dans sa **version officielle** complète. Une source citée sur une
carte mène au point en clair ; de là, « Afficher le texte officiel » montre le passage exact, surligné.

| Texte | Source importée | Ce qui fait foi |
|---|---|---|
| RGPD, AI Act | Office des publications de l'UE (Cellar), version du Journal officiel, non consolidée | le Journal officiel de l'UE |
| Loi Informatique et Libertés | version consolidée publiée par la CNIL (Légifrance refuse les programmes) | Légifrance |
| RGAA 4.1 | fichier des critères de la DINUM ; thème = article, critère = paragraphe, test = point | accessibilite.numerique.gouv.fr |
| Licences ODbL, CC BY-SA | non importées : liens vers les originaux, en anglais | les sites des licences |

Les textes du Journal officiel sont réutilisables en citant la source (décision 2011/833/UE). Les
modifications ultérieures, par exemple celles de l'AI Act, sont à suivre dans la veille
réglementaire, puis à réimporter.

Les explications « en clair » ne sont pas un avis juridique.
