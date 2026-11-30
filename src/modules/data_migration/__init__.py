"""data_migration — the researches of a urb-research snapshot brought into this installation
(level 3).

A person runs it from the migration page of the settings: the archive, a check of it, a copy of the
installation, then the tables piece by piece. No module depends on it.
"""

from src.modules.data_migration.module import DataMigrationModule

__all__ = ["DataMigrationModule"]
