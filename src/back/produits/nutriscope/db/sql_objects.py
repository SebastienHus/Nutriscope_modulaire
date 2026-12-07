"""Les objets PostgreSQL du schéma qui ne sont pas des tables : extension ``pg_trgm`` et fonction ``normalize_text``.

L'ORM ne sait pas les décrire ; ``alembic_utils`` le fait. Déclarés ici, ils sont suivis par
``alembic revision --autogenerate`` comme les tables de ``models.py`` : un changement de leur
définition produit sa migration, sans rien écrire à la main. ``migrations/env.py`` les enregistre
(``register``) et place leur création avant celle des tables, dont les index s'en servent.

Module à part de ``models.py`` : l'API importe les modèles sans dépendre d'Alembic.
"""

from __future__ import annotations

from alembic_utils.pg_extension import PGExtension
from alembic_utils.pg_function import PGFunction
from alembic_utils.replaceable_entity import register_entities

from nutriscope.catalog import _ACCENTED, _PLAIN

SCHEMA = "public"

# Trigrammes : index des recherches LIKE '%mot%' (idx_*_name_search)
PG_TRGM = PGExtension(schema=SCHEMA, signature="pg_trgm")

# Minuscules, accents retirés : construite à partir des tables de nutriscope/catalog.py, pour que
# Python (`normalize_text`) et SQL ignorent exactement les mêmes accents. IMMUTABLE : utilisable
# dans un index.
NORMALIZE_TEXT = PGFunction(
    schema=SCHEMA,
    signature="normalize_text(value text)",
    definition=f"""RETURNS text
    LANGUAGE sql IMMUTABLE PARALLEL SAFE
    RETURN translate(lower(coalesce(value, '')), '{_ACCENTED}', '{_PLAIN}')""",
)

ENTITIES = [PG_TRGM, NORMALIZE_TEXT]


def register() -> None:
    """Fait suivre ces objets par l'autogénération d'Alembic (et par ``compare_metadata``)."""
    register_entities(ENTITIES)
