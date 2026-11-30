"""ORM models of ``handbook``. Importing the package registers the tables in ``Base.metadata``.

``models/file.py`` pulls in the ``core_storage`` models, the target of its FK: every schema built
from these models has the storage tables too.
"""

from src.modules.handbook.models.file import HandbookFile
from src.modules.handbook.models.handbook import Handbook
from src.modules.handbook.models.mount import HandbookMount
from src.modules.handbook.models.page import HandbookPage

__all__ = ["Handbook", "HandbookFile", "HandbookMount", "HandbookPage"]
