# NutriScope modulaire

Ma version de NutriScope : **un dossier par module** dans `src/back/`, et un **routeur maison**
devant, seul point d'entrée du front. Le dépôt d'équipe (`Nutriscope_team_delegue`) est branché
comme source (`git remote equipe`) ; chaque module y a été pris par un commit d'import qui cite
sa branche et son commit d'origine (`git log --oneline`).

- Le pourquoi : [docs/REFLEXION_ARCHITECTURE_NUTRISCOPE.md](docs/REFLEXION_ARCHITECTURE_NUTRISCOPE.md)
- La feuille de route : [docs/PLAN_REFACTO_MODULAIRE.md](docs/PLAN_REFACTO_MODULAIRE.md)
- **Les modules et leur origine** (collectif = à refaire moi-même) : [docs/modules.md](docs/modules.md)
- Les routes : [docs/routes.md](docs/routes.md) · le contrat du front : [docs/contrat-front.md](docs/contrat-front.md)

## Organisation

```
src/back/
  gateway/          le routeur (gateway/) et ses tests ; pas de module.toml : il n'est pas un module
  <module>/
    module.toml     sa description : origine, type, TP, dossiers de code, entrypoint, santé
    ...             son code, ses tests, notebooks et docs, dans la forme qu'il a déjà
poc/routeur_maison/ la preuve de concept, isolée (démo orale : presenter.bat)
data-nutriscope/    jeu partagé (échantillon, jeu ML)
data/               jonction vers data/ du dépôt d'équipe (16 Go, non versionné)
```

**Trois types de modules.** Seuls les `service` reçoivent des requêtes. Une `bibliotheque` est du
code importé par les services ; un `job` se lance une fois (pipeline de données). Un micro-service
coûte un processus, un conteneur et une sonde de santé : il ne se justifie que s'il répond à des requêtes.

**Le code collectif n'est pas réécrit.** Le paquet `nutriscope` de l'équipe est réparti entre les
dossiers des modules, sans `__init__.py` à sa racine (paquet d'espace de noms, PEP 420) : chaque
`import nutriscope.xxx` marche tel quel, quel que soit le dossier où vit `xxx.py`. Les seules
retouches portent sur les chemins vers la racine du dépôt, et sont citées dans chaque commit d'import.

## Installation

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python src/back/gateway/gateway/paths.py      # .pth : le code des modules devient importable
cmd //c "mklink /J data ..\Nutriscope_team_delegue\data"     # les données du pipeline
cp ../Nutriscope_team_delegue/.env .                         # réglages (modèle, base) ; jamais versionné
```

Après l'ajout d'un module : `python -m gateway.paths`, puis `python -m gateway.scan`
(manifestes complétés, `docs/modules.md` et `docs/routes.md` régénérés).

## Lancer

```bash
.venv/Scripts/python -m pytest                                   # tous les modules (550 tests)
.venv/Scripts/python -m uvicorn gateway.main:app --port 8100     # http://127.0.0.1:8100/docs
```

Le routeur démarre même si une dépendance manque : un module qui ne démarre pas répond 503 avec
la raison, les autres servent. `/api/health` dit qui répond, `/ready` qui est prêt.
