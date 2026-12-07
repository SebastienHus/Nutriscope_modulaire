"""Environnement Alembic : à quelle base se connecter, et contre quel schéma comparer.

Trois façons d'arriver ici :
- depuis Python (``nutriscope.db.migrate``) : la connexion est fournie dans ``config.attributes`` ;
- en ligne de commande (``alembic ...`` à la racine du dépôt) : l'URL est construite à partir des
  identifiants du pipeline (``nutriscope.options.db_credentials``) et de ``options.ini`` ;
- en mode hors ligne (``alembic upgrade head --sql``) : aucune connexion, le SQL des migrations est
  écrit sur la sortie standard, pour être relu ou appliqué à la main (``psql -f``). Une plage se
  donne sous la forme ``alembic upgrade 0001:0002 --sql``.

``target_metadata`` est le schéma des modèles : ``alembic revision --autogenerate`` et
``alembic check`` comparent la base à ces classes, et aux objets de ``sql_objects`` (extension,
fonction), suivis par ``alembic_utils``.

Une migration autogénérée ne demande aucune retouche : ``prepare_revision`` lui donne le numéro
suivant sur 4 chiffres (``0002``, ``0003``…, sauf ``--rev-id`` explicite), et place la création de
l'extension et de la fonction avant celle des tables (leurs index s'en servent), leur suppression
après celle des tables.
"""

from __future__ import annotations

import sys
from logging.config import fileConfig

from alembic import context
from alembic.script import ScriptDirectory
from alembic_utils.reversible_op import ReversibleOp
from sqlalchemy import create_engine

from nutriscope.db import sql_objects
from nutriscope.db.migrate import database_url
from nutriscope.db.models import Base

target_metadata = Base.metadata
sql_objects.register()

if context.config.config_file_name is not None:       # ligne de commande : journal configuré par alembic.ini
    fileConfig(context.config.config_file_name)


def command_line_url():
    from nutriscope.options import CONFIG_PATH, db_credentials, read_options

    credentials = db_credentials()
    if credentials is None:
        raise SystemExit("Aucun mot de passe PostgreSQL : définir POSTGRES_PASSWORD ou créer secrets/db_password.txt")
    return database_url(read_options(CONFIG_PATH)["database"]["name"], **credentials)


def next_revision_id() -> str:
    """Numéro de la prochaine révision : le plus grand numéro existant plus un, sur 4 chiffres (``0002``)."""
    scripts = ScriptDirectory.from_config(context.config)
    numbers = [int(script.revision) for script in scripts.walk_revisions() if script.revision.isdigit()]
    return f"{max(numbers, default=0) + 1:04d}"


def order_operations(script) -> None:
    """Objets ``alembic_utils`` (extension, fonction) d'abord à la montée, en dernier à la descente.

    ``alembic_utils`` ajoute leurs opérations après celles des tables : un index sur
    ``normalize_text(name)`` serait alors créé avant la fonction, et la migration échouerait.
    """
    upgrade, downgrade = script.upgrade_ops.ops, script.downgrade_ops.ops
    upgrade.sort(key=lambda operation: not isinstance(operation, ReversibleOp))     # tri stable
    downgrade.sort(key=lambda operation: isinstance(operation, ReversibleOp))


def prepare_revision(migration_context, revision, directives) -> None:
    """Appelée par ``alembic revision`` : numérote la révision, puis ordonne ses opérations."""
    command_options = context.config.cmd_opts
    explicit_id = command_options is not None and getattr(command_options, "rev_id", None)
    for script in directives:
        if not explicit_id:
            script.rev_id = next_revision_id()
        order_operations(script)


def run_migrations(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True,
                      process_revision_directives=prepare_revision)
    with context.begin_transaction():
        context.run_migrations()


def run_without_database() -> None:
    """Sans connexion, seul le dialecte compte (pas de mot de passe) : mode hors ligne, où le SQL des
    migrations est écrit au lieu d'être exécuté, et ``alembic revision`` sans ``--autogenerate``."""
    if not context.is_offline_mode():
        # alembic revision : rien n'est exécuté, seule process_revision_directives compte. as_sql :
        # Alembic ne cherche pas la révision courante dans la base
        context.configure(dialect_name="postgresql", target_metadata=target_metadata, as_sql=True,
                          process_revision_directives=prepare_revision)
        context.run_migrations()
        return
    # normalize_text contient des lettres accentuées, que la console Windows (cp1252) ne sait pas toutes écrire
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    context.configure(dialect_name="postgresql", target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def empty_revision_requested() -> bool:
    """``alembic revision`` sans ``--autogenerate`` : migration à écrire à la main, la base n'est pas lue."""
    return getattr(context.config.cmd_opts, "autogenerate", None) is False


connection = context.config.attributes.get("connection")
if context.is_offline_mode() or empty_revision_requested():
    run_without_database()
elif connection is not None:
    run_migrations(connection)
else:
    engine = create_engine(command_line_url())
    try:
        with engine.connect() as connection:
            run_migrations(connection)
            connection.commit()
    finally:
        engine.dispose()
