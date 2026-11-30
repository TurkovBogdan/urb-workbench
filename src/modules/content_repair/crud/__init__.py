"""CRUD of ``content_repair``: the module has no table of its own and reads the other modules' —
``codes`` gives a table's codes for the map, ``texts`` walks a kind's texts piece by piece. It
writes nothing: a rewritten text goes back through its owner (``kinds``)."""
