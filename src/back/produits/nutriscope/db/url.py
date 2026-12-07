"""URL de connexion à la base PostgreSQL NutriScope.

Module à part, sans dépendance à Alembic : lire le catalogue (``db.catalog.SqlCatalog``) ne doit pas
demander l'outil de migration. ``db.migrate`` le réimporte pour ses propres utilisateurs.
"""

from __future__ import annotations

from sqlalchemy import URL


def database_url(database: str, username: str, password: str, host: str = "localhost", port: int = 5432) -> URL:
    """URL SQLAlchemy de la base PostgreSQL (pilote psycopg 3)."""
    return URL.create("postgresql+psycopg", username=username, password=password, host=host, port=port,
                      database=database)
