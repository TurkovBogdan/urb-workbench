"""core_connectors — access to external services.

The module faces outward through the ``service`` facade: ``open_connector(service)`` returns a
connector bound to an access record, or a typed refusal. Inside are ``connectors/`` (what exists:
passports and the registry) and ``access/`` (what we hold: records, their encryption and cache).
The module is self-contained — its own table, migrations, API and frontend — and the dependency
always runs one way: other modules depend on it.
"""

from src.modules.core_connectors.module import CoreConnectorsModule
from src.modules.core_connectors.service import open_connector

__all__ = ["CoreConnectorsModule", "open_connector"]
