"""core_lookup — what an entity code stands for, for codes of any module, in one request.

The module that owns the codes registers a prefix and its ``preview`` handler
(``register_type``); the interface asks ``POST /internal/core/lookup/preview``. The registered
prefixes are the installation's code words: whoever needs the whole vocabulary reads it here
(``registered_types``, ``type_for``) once the modules are configured.
"""

from src.modules.core_lookup.module import CoreLookupModule
from src.modules.core_lookup.registry import (
    HOLDER_FILTER,
    WORKSPACE_FILTER,
    Filters,
    LookupType,
    Miss,
    Preview,
    PreviewResult,
    register_type,
    registered_types,
    type_for,
)

__all__ = [
    "CoreLookupModule",
    "Filters",
    "HOLDER_FILTER",
    "LookupType",
    "Miss",
    "Preview",
    "PreviewResult",
    "WORKSPACE_FILTER",
    "register_type",
    "registered_types",
    "type_for",
]
