"""The tools of the ``research`` server — a file per area, as urb-research laid them out.

Each file has ``register(mcp)`` and holds ``FastMCP`` only under ``TYPE_CHECKING``: the module is
pulled in by ``build_modules()``, and the worker must stay without the fork. A typed argument is
parsed by the domain's ``bare_code(value, prefix)`` — a code of a foreign type is refused naming both
types, before anything is read; a tool that takes a code of any type reads its type word with the
domain's ``code_prefix``. A refusal is a ``ValueError``, which the fork hands to the agent as a
``ToolError`` with its text.
"""
