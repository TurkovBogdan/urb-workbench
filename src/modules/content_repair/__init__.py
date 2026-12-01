"""content_repair — the codes quoted in every text brought to the current words (the top level).

A person runs it from the error repair page of the settings: a copy of the installation, the map
of codes, then the texts of every module piece by piece. No module depends on it.
"""

from src.modules.content_repair.module import ContentRepairModule

__all__ = ["ContentRepairModule"]
