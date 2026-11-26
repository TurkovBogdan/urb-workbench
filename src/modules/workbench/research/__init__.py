"""The ``research`` MCP server — the agent's way into the ``research`` module.

A second server of this module, not a part of the first: its own tools — urb-research's thirty,
under the same names, with the same arguments and answers — its own instructions and its own skills
(``body-markup``, ``mermaid``). Researches belong to the whole installation, so nothing here asks for
a workspace; and none of the ``workbench`` server's shared registries (the fence, ``content_*``,
``delete``, ``interface_open``, the file holders) knows a research type — each server reads its own
codes, and the ``workbench`` surface stays as it was.

The token is checked by the module's one resolver (``auth.py``): a server needs no gate of its own.
The domain — rows, rules, the search of an area, the refetch, the body editor — is ``research``'s;
the tools here are a thin adapter over it, and the wording of what the agent reads is theirs.
"""
