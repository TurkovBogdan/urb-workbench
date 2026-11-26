"""The tools a chat's model calls in the loop (``services/sessions.py::chat_turn``).

``base.py`` — the contract of a tool and of its result, ``source.py`` — the registry of the source
that connects a turn to the installation's MCP servers. The module makes no tools of its own.
"""
