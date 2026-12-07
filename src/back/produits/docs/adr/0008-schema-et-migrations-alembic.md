# ADR 0008 — Le schéma PostgreSQL est décrit par les modèles ORM et appliqué par Alembic

Date : 01/12/2026 — Statut : **acceptée** — Concerne la base du catalogue (TP 4) et l'API du TP 23

## Contexte

Jusqu'au TP 23, le schéma de la base `nutriscope` était un script SQL écrit à la main,
`schema_nutriscope.sql` (577 lignes), que `create_database.init_database` rejouait à l'aide de
`sqlparse`. Ce choix avait trois limites :

- **Les bornes métier étaient recopiées en dur.** Les contraintes CHECK (0–100 g, 0–900 kcal,
  grades, rayons PNNS, longueurs de code-barres) reprenaient à la main les constantes que le
  nettoyage lit dans `nutriscope/schema.py`. Une borne modifiée d'un côté n'était pas répercutée
  de l'autre.
- **Le schéma ne pouvait pas évoluer.** Toute modification imposait de rejouer le script, donc de
  reconstruire la base, et il n'existait aucun historique des versions.
- **L'API lit la base à travers l'ORM SQLAlchemy.** Avec un schéma en SQL, ses classes ne
  pouvaient être qu'une copie des tables, maintenue à la main.

Le TP 23 passe donc d'un schéma écrit en SQL à un schéma décrit par l'ORM.

## Options étudiées

| Option | Pour | Contre |
|---|---|---|
| Garder le script SQL (et des scripts de migration SQL écrits à la main) | rien à changer ; SQL lisible directement | bornes recopiées ; les classes ORM de l'API restent une copie ; migrations à écrire et à ordonner à la main |
| ORM seul, `Base.metadata.create_all` | une seule source, simple | pas d'évolution sur une base existante ; ni l'extension `pg_trgm` ni la fonction `normalize_text` |
| ORM + Alembic, le pipeline réinitialise la base (`downgrade base` puis `upgrade head`) | une seule source, historique versionné, migrations autogénérées ; le pipeline reste rejouable | le pipeline efface les données à chaque exécution |
| ORM + Alembic, le pipeline applique seulement `upgrade head` | conserve les données | le chargement par `COPY` suppose des tables vides : il faudrait un chargement incrémental (upsert), hors périmètre |

## Décision

**ORM + Alembic, avec réinitialisation par le pipeline.**

- `src/nutriscope/db/models.py` est la **source unique** du schéma. Les CHECK y sont calculées à
  partir des constantes de `nutriscope.schema`. Les objets propres à PostgreSQL (regex, index GIN)
  portent `ddl_if(dialect="postgresql")`, ce qui permet aux tests de l'API de créer les tables
  sur SQLite.
- `src/nutriscope/db/sql_objects.py` déclare l'extension `pg_trgm` et la fonction `normalize_text`
  via `alembic_utils`. L'autogénération les suit comme les tables. Le module est séparé des
  modèles : l'API importe les modèles sans dépendre d'Alembic, qui ne fait pas partie de
  `api/requirements.txt`.
- L'historique se trouve dans `src/nutriscope/db/migrations/versions/`. Les fichiers sont nommés
  `<numéro sur 4 chiffres>_nutriscope_schema.py` (`0001`, `0002`…). Le numéro est attribué par
  `env.py` (`next_revision_id`), sauf si `--rev-id` est donné ; la description reste dans la
  docstring.
- **Le pipeline** (`python -m nutriscope.pipeline`, `python -m nutriscope.create_database`)
  appelle `migrate.reset` : retour à zéro par les migrations, puis `upgrade head`, puis chargement
  par `COPY`. Une base créée avant Alembic (sans table `alembic_version`) est vidée par
  `drop_all`, puis recréée.
- **Une migration incrémentale**, qui conserve les données, ne passe que par la ligne de commande,
  à la racine du dépôt :

  ```
  alembic revision --autogenerate -m "description"   # après une modification de models.py
  alembic upgrade head                               # appliquer
  alembic upgrade head --sql                         # hors ligne : écrire le SQL sans l'exécuter
  alembic check                                      # la base est-elle à jour des modèles ?
  ```

## Conséquences

- `schema_nutriscope.sql` est supprimé, et `sqlparse` avec lui. Une modification du schéma se fait
  dans `models.py`, puis on génère une migration et on la relit : on n'écrit plus de SQL à la main.
- L'API et le pipeline partagent les mêmes classes : `nutriscope_api/db/models.py` est remplacé par
  `nutriscope.db.models`.
- **Le pipeline est destructif** : chaque exécution efface la base et la recharge. C'est le
  comportement voulu tant que la base n'est remplie que par le pipeline. Si un jour l'API écrit
  des données (comptes, favoris…), il faudra passer à `upgrade head` et à un chargement
  incrémental, et réviser cet ADR.
- **Alembic ne compare pas les CHECK.** Une borne modifiée dans `schema.py` demande une migration
  écrite à la main (`op.drop_constraint` puis `op.create_check_constraint`).
  `tests/test_db_schema.py` le vérifie : il compare les CHECK de la base migrée à celles des
  modèles, telles que PostgreSQL les normalise.
- `env.py` remet la création de l'extension et de la fonction avant celle des tables. Sinon, les
  index sur `normalize_text(name)` seraient créés avant la fonction.
- Le mode hors ligne permet de remettre un script SQL à relire, ou à appliquer avec `psql -f`,
  sans donner d'accès à la base.
- Une base existante créée par l'ancien script doit être réinitialisée par le pipeline. Les
  `idx_<tag>_name` de l'ancien schéma ne sont pas repris : ils doublaient l'index créé par
  `UNIQUE(name)`. Une telle base marquée `alembic stamp 0001` les conserverait, et `alembic check`
  signalerait leur suppression.

