# Contribuer à NutriScope modulaire

Les règles reprennent celles de l'équipe (`Nutriscope_team_delegue/CONTRIBUTING.md`, TP 3),
adaptées à ce dépôt. Elles valent pour tout le monde, y compris les sessions d'assistant de code.

## Branches

- **Jamais de commit direct sur `main`.** Une branche par sujet, créée depuis `main` à jour.
- Nom de la branche :
  - `feature/<nom-court>` : une nouvelle fonctionnalité ou un nouveau module ;
  - `fix/<nom-court>` : la correction d'un bug ;
  - `docs/<nom-court>` : la documentation seule.
- Le nom court est en minuscules, les mots séparés par des tirets : `feature/module-cadrage`.

## Messages de commit

Format Conventional Commits :

```
type(contexte): description courte en minuscule
```

| Type | Quand |
|---|---|
| `feat` | une fonctionnalité nouvelle |
| `fix` | une correction de bug |
| `docs` | la documentation seule |
| `refactor` | du code réorganisé, sans bug corrigé ni fonctionnalité ajoutée |
| `test` | des tests ajoutés ou corrigés, sans changer le code testé |
| `chore` | l'outillage, la configuration, les données partagées : rien qui change le comportement |

- **Le contexte** est le nom du module touché (`cadrage`, `front`, `gateway`, `rag`…), ou plusieurs
  séparés par une virgule. Sans contexte seulement quand le commit touche tout le dépôt.
- **La description** commence par une minuscule, sauf un sigle (`GET`, `README`, `RGPD`), et dit
  ce que le commit apporte.
- Un corps est bienvenu quand le pourquoi ne se voit pas dans le code.

Exemples : `feat(cadrage): module du cadrage du projet, bloc 1 et jalon j2`,
`fix(substitution): dossier tests dans le pythonpath`, `docs: recensement des modules et des routes`.

## Avant de fusionner

1. Les tests passent : `.venv/Scripts/python -m pytest` (tous les modules), ou au moins ceux du
   module touché et `src/front/tests`.
2. Après l'ajout d'un module : `python -m gateway.paths`, puis `python -m gateway.scan`, et les
   fichiers régénérés (`docs/modules.md`, `docs/routes.md`) sont commités avec le module.
3. La branche est fusionnée dans `main` par une pull request sur GitHub, ou à défaut par
   `git merge --no-ff`, pour que la branche reste visible dans l'historique.
4. La branche fusionnée est supprimée.

## Historique d'avant ces règles

Le dépôt a été monté le 07/12/2026 par import des modules depuis le dépôt d'équipe : ces
35 premiers commits ont été faits directement sur `main`. Ils n'ont pas été réécrits, car
`main` était déjà publié. Les règles ci-dessus s'appliquent à partir du 09/12/2026.
