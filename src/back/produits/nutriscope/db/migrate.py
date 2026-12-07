"""Migrations Alembic de la base NutriScope : appliquer, réinitialiser, vérifier.

Le schéma est décrit par les classes de ``nutriscope.db.models`` ; les migrations (dossier
``migrations/versions``) en sont l'historique, appliqué dans l'ordre. Ce module les pilote depuis
Python (pipeline, tests) ; en ligne de commande, ``alembic.ini`` à la racine du dépôt :

    alembic upgrade head                                  # appliquer les migrations
    alembic revision --autogenerate -m "description"      # après une modification des modèles
    alembic check                                         # la base est-elle à jour des modèles ?

Identifiants : ceux du pipeline (``nutriscope.options.db_credentials``), base ``[database] name``
de ``options.ini``.
"""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection, Engine

from .models import Base
from .url import database_url  # noqa: F401  (réexportée : pipeline, migrations/env.py, tests)

MIGRATIONS_PATH = Path(__file__).parent / "migrations"
VERSION_TABLE = "alembic_version"


def alembic_config(connection: Connection | None = None) -> Config:
    """Configuration Alembic sans ``alembic.ini`` : le dossier des migrations, et la connexion à utiliser."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_PATH))
    if connection is not None:
        config.attributes["connection"] = connection      # lue par migrations/env.py
    return config


def upgrade(engine: Engine, revision: str = "head") -> None:
    """Applique les migrations jusqu'à ``revision``, dans une seule transaction."""
    with engine.begin() as connection:
        command.upgrade(alembic_config(connection), revision)


def reset(engine: Engine) -> None:
    """Supprime le schéma NutriScope (tables, données, fonction) puis le recrée par les migrations.

    Une base suivie par Alembic est ramenée à zéro par ses migrations (``downgrade base``). Une base
    créée avant Alembic (ancien script ``schema_nutriscope.sql``) n'a pas de table ``alembic_version`` :
    ses tables, toutes décrites par les modèles, sont supprimées directement, avec la fonction et
    l'extension (la migration initiale les recrée).
    """
    with engine.begin() as connection:
        if inspect(connection).has_table(VERSION_TABLE):
            command.downgrade(alembic_config(connection), "base")
        else:
            Base.metadata.drop_all(connection)
            connection.execute(text("DROP FUNCTION IF EXISTS normalize_text(text)"))
            connection.execute(text("DROP EXTENSION IF EXISTS pg_trgm"))
    upgrade(engine)


def current_revision(engine: Engine) -> str | None:
    """La révision appliquée à la base, ou ``None`` si elle n'est pas suivie par Alembic."""
    from alembic.runtime.migration import MigrationContext

    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()
