# Contribuer à NutriScope modulaire

Les règles reprennent celles de l'équipe (`Nutriscope_team_delegue/CONTRIBUTING.md`, TP 3),
adaptées à ce dépôt. Elles valent pour tout le monde, y compris les sessions d'assistant de code.

## Branches

- **Jamais de commit direct sur `main` ni sur `develop`.**
  - `develop` est la branche d'intégration : elle reçoit les branches de travail quand elles sont stables.
  - `main` ne reçoit que `develop`, pour une version stable (un jalon, la soutenance).
- **Une branche par module**, créée depuis `develop` à jour : `feature/module-<module>`
  (`feature/module-dossier`, `feature/module-front`…). Elle vit aussi longtemps que le module :
  on y revient pour chaque ajout. Un travail qui touche deux modules se fait sur deux branches.
- Pour un sujet ponctuel qui n'est pas un module :
  - `fix/<nom-court>` : la correction d'un bug ;
  - `docs/<nom-court>` : la documentation seule.
- Le nom court est en minuscules, les mots séparés par des tirets.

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
3. La branche est fusionnée dans `develop` par une pull request sur GitHub, ou à défaut par
   `git merge --no-ff`, pour que la branche reste visible dans l'historique.
4. **La branche n'est pas supprimée** : elle est remise à jour depuis `develop`, puis poussée, pour
   repartir d'elle au prochain ajout :

   ```bash
   git switch feature/module-dossier
   git merge --ff-only develop   # ou « git merge develop » si la branche a des commits en propre
   git push
   ```

5. Une version stable : `develop` est fusionnée dans `main` (`git merge --no-ff develop`).

## Plusieurs sessions sur le même dépôt

Plusieurs sessions (personnes ou assistants de code) travaillent en même temps sur ce dépôt.
Une copie de travail n'a qu'une branche à la fois : si une session change de branche, les
commits d'une autre partent sur la mauvaise branche.

- **Une copie de travail par branche** : `git worktree add ../Nutriscope_modulaire_<module> feature/module-<module>`.
- **Vérifier la branche avant chaque commit** : `git branch --show-current`.
- **Ne jamais changer de branche dans une copie de travail qu'une autre session utilise** sans
  l'avoir prévenue.

## Historique d'avant ces règles

Le dépôt a été monté le 07/12/2026 par import des modules depuis le dépôt d'équipe : ces
35 premiers commits ont été faits directement sur `main`. Ils n'ont pas été réécrits, car
`main` était déjà publié. Les règles ci-dessus s'appliquent à partir du 09/12/2026 ; `develop`
et les branches par module datent du même jour.
