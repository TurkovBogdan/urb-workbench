"""Module levels on the backend: a module imports only what lies strictly below it.

The application's modules are stacked, and the stack is what lets one be removed or added without
touching its neighbours:

- level 1 — ``workspace``, ``notes``, ``web_search``: the base entities, importing no
  application module;
- level 2 — ``tasks``, ``handbook``, ``research``: domains on top of them;
- level 3 — ``workbench``: the agent surface, built on every domain below it; ``data_migration``:
  the research import from a urb-research snapshot into ``research`` and ``web_search``, and
  nothing may depend on it — the content repair included;
- level 4 — ``content_repair``: rewrites the codes quoted in every module's texts, and nothing may
  depend on it — the research import included.

A module of level N may import modules of levels below N only — not its own level, not above.
The platform (``src/core`` and every ``core_*`` module) sits under all of them and imports none.
Every ``src/modules`` package must be one or the other: a new module that is not given a level
here fails the census below, rather than slipping past the check unclassified.

The domain modules also carry no agent-surface code: no ``mcp/`` package and no ``fastmcp``
import — that is all ``workbench``'s.

A module that publishes a surface (``PUBLISHED_SURFACES``) is reached from outside through it
alone: the other modules and ``src/apps`` import that surface or the package itself for what its
``__init__`` exports (the module class), never its CRUD, services or settings.

Imports are read with ``ast`` from every ``.py`` file, function bodies and ``TYPE_CHECKING``
blocks included: a deferred import is still a dependency, only a later one. The frontend's own
boundaries are ``test_web_layer_boundaries.py``.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.pure

_SRC = Path(__file__).resolve().parents[2] / "src"
_MODULES = _SRC / "modules"
_PLATFORM_PREFIX = "core_"

LEVELS = {
    "workspace": 1,
    "web_search": 1,
    "tasks": 2,
    "handbook": 2,
    "research": 2,
    "workbench": 3,
    "data_migration": 3,
    "content_repair": 4,
}

# What only the agent surface may hold.
_AGENT_SURFACE_IMPORTS = ("fastmcp",)

# A module → the one submodule the rest of the application may import from it.
PUBLISHED_SURFACES = {"web_search": "service"}


def _imported(path: Path) -> set[str]:
    """Every absolute module name a file imports, wherever in the file the import sits."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def _module_of(name: str) -> str | None:
    """``src.modules.tasks.crud.task`` → ``tasks``; anything outside ``src.modules`` → ``None``."""
    parts = name.split(".")
    if parts[:2] == ["src", "modules"] and len(parts) > 2:
        return parts[2]
    return None


def _python_files(root: Path) -> list[Path]:
    return sorted(path for path in root.rglob("*.py") if "__pycache__" not in path.parts)


def level_violations(modules_root: Path, levels: dict[str, int]) -> list[str]:
    """``file → module`` imports that point at the importer's own level or above.

    A leveled module importing a platform module is fine; a platform module importing a leveled
    one is not — the platform sits under every level.
    """
    found = []
    for package in sorted(p for p in modules_root.iterdir() if (p / "__init__.py").is_file()):
        own = package.name
        own_level = levels.get(own, 0)
        for path in _python_files(package):
            for target in sorted({_module_of(name) for name in _imported(path)} - {None, own}):
                target_level = levels.get(target, 0)
                if target_level and target_level >= own_level:
                    found.append(
                        f"{path.relative_to(modules_root)} (level {own_level}) imports "
                        f"{target} (level {target_level})"
                    )
    return found


def _packages() -> list[str]:
    return sorted(p.name for p in _MODULES.iterdir() if (p / "__init__.py").is_file())


def _package_exports(package: Path) -> set[str]:
    """The names a package's ``__init__`` lists in ``__all__``."""
    tree = ast.parse((package / "__init__.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "__all__" for target in node.targets
        ):
            return {element.value for element in node.value.elts}
    return set()


def _reaches_past_the_surface(
    node: ast.AST, package: str, surface: str, exports: set[str]
) -> str | None:
    """The name an import takes from ``package`` past its surface; ``None`` — the import is fine."""
    root = f"src.modules.{package}"
    allowed = {root, f"{root}.{surface}"}
    if isinstance(node, ast.Import):
        for alias in node.names:
            if alias.name.startswith(f"{root}.") and alias.name not in allowed:
                return alias.name
        return None
    if not isinstance(node, ast.ImportFrom) or node.level != 0 or not node.module:
        return None
    if node.module == root:
        stray = [alias.name for alias in node.names if alias.name not in exports | {surface}]
        return f"{root}.{stray[0]}" if stray else None
    if node.module.startswith(f"{root}.") and node.module != f"{root}.{surface}":
        return node.module
    return None


def surface_violations(src_root: Path, surfaces: dict[str, str]) -> list[str]:
    """``file → name`` imports that reach into a published module past its surface, from any
    other package of ``src/modules`` or from ``src/apps``."""
    modules_root = src_root / "modules"
    found = []
    for package, surface in surfaces.items():
        exports = _package_exports(modules_root / package)
        outside = [
            path
            for path in _python_files(src_root)
            if (modules_root / package) not in path.parents
        ]
        for path in outside:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                name = _reaches_past_the_surface(node, package, surface, exports)
                if name is not None:
                    found.append(f"{path.relative_to(src_root)} imports {name}")
    return found


# ── the real tree ─────────────────────────────────────────────────────────────


def test_every_module_is_either_platform_or_has_a_level():
    unclassified = [
        name
        for name in _packages()
        if not name.startswith(_PLATFORM_PREFIX) and name not in LEVELS
    ]

    assert unclassified == [], f"give these a level in LEVELS: {unclassified}"


def test_no_module_imports_its_own_level_or_above():
    assert level_violations(_MODULES, LEVELS) == []


def test_no_module_depends_on_the_content_repair():
    """The repair walks every module's texts and is called by none — the research import included:
    the two run in any order, and a reference to what the import has not brought yet waits for the
    next run. A module set above it some day would still be refused here."""
    assert _importers_of("content_repair") == []


def test_no_module_depends_on_the_data_migration():
    """The import writes into ``research`` and ``web_search`` and is called by none — the content
    repair included: the two run in any order. Nothing leaning on it, the module goes whole once
    the migration is over; the level alone would let ``content_repair``, a level above, import it."""
    assert _importers_of("data_migration") == []


def _importers_of(module: str) -> list[str]:
    """``file imports module`` for every file of another package of ``src/modules`` that does."""
    return [
        f"{path.relative_to(_MODULES)} imports {module}"
        for package in _packages()
        if package != module
        for path in _python_files(_MODULES / package)
        if module in {_module_of(name) for name in _imported(path)}
    ]


def test_the_core_imports_no_application_module():
    offenders = [
        f"{path.relative_to(_SRC)} imports {target}"
        for path in _python_files(_SRC / "core")
        for target in sorted({_module_of(name) for name in _imported(path)} - {None})
        if target in LEVELS
    ]

    assert offenders == []


@pytest.mark.parametrize("module", [name for name, level in LEVELS.items() if level < 3])
def test_a_domain_module_holds_no_agent_surface(module):
    package = _MODULES / module
    offenders = [
        f"{path.relative_to(_MODULES)} imports {name}"
        for path in _python_files(package)
        for name in sorted(_imported(path))
        if name.split(".")[0] in _AGENT_SURFACE_IMPORTS
    ]

    assert not (package / "mcp").exists()
    assert offenders == []


def test_a_published_module_is_reached_through_its_surface_alone():
    assert surface_violations(_SRC, PUBLISHED_SURFACES) == []


# ── the check itself can go red ───────────────────────────────────────────────


def _tree(root: Path, files: dict[str, str]) -> Path:
    for relative, text in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.mark.parametrize(
    ("importer", "line"),
    [
        ("tasks", "from src.modules.workbench.server import mcp_server"),
        ("web_search", "import src.modules.workspace.crud"),
        ("workspace", "    from src.modules.tasks import models  # deferred, still a dependency"),
        ("core_changes", "from src.modules.tasks.models import TasksNote"),
    ],
)
def test_an_import_at_the_same_level_or_above_is_caught(tmp_path, importer, line):
    body = f"def late():\n{line}\n" if line.startswith(" ") else f"{line}\n"
    root = _tree(
        tmp_path,
        {
            "workspace/__init__.py": "",
            "web_search/__init__.py": "",
            "tasks/__init__.py": "",
            "workbench/__init__.py": "",
            "core_changes/__init__.py": "",
            f"{importer}/offender.py": body,
        },
    )

    assert len(level_violations(root, LEVELS)) == 1


@pytest.mark.parametrize(
    "line",
    [
        "from src.modules.web_search.crud import page as page_crud",
        "from src.modules.web_search.services.search import search",
        "import src.modules.web_search.settings",
        "from src.modules.web_search import settings",
        "    from src.modules.web_search.models import WebSearchPage  # deferred, still a dependency",
    ],
)
def test_an_import_past_the_surface_is_caught(tmp_path, line):
    body = f"def late():\n{line}\n" if line.startswith(" ") else f"{line}\n"
    src = _tree(
        tmp_path,
        {
            "modules/web_search/__init__.py": '__all__ = ["WebSearchModule"]\n',
            "modules/web_search/service.py": "",
            "modules/research/offender.py": body,
        },
    )

    assert len(surface_violations(src, PUBLISHED_SURFACES)) == 1


def test_the_surface_and_the_package_exports_pass(tmp_path):
    src = _tree(
        tmp_path,
        {
            "modules/web_search/__init__.py": '__all__ = ["WebSearchModule"]\n',
            "modules/web_search/service.py": "",
            "modules/web_search/crud/page.py": "from src.modules.web_search.models import WebSearchPage\n",
            "modules/research/user.py": (
                "from src.modules.web_search import service as web_search\n"
                "from src.modules.web_search.service import WebSearchPage\n"
                "import src.modules.web_search.service\n"
            ),
            "apps/app/modules.py": "from src.modules.web_search import WebSearchModule\n",
        },
    )

    assert surface_violations(src, PUBLISHED_SURFACES) == []


def test_an_import_from_below_or_from_the_platform_passes(tmp_path):
    root = _tree(
        tmp_path,
        {
            "workspace/__init__.py": "from src.modules.core_changes import bus\n",
            "tasks/__init__.py": "from src.modules.workspace.crud import workspace\n",
            "workbench/__init__.py": (
                "from src.modules.tasks.crud import task\nfrom src.modules.web_search import service\n"
            ),
            "core_changes/__init__.py": "",
        },
    )

    assert level_violations(root, LEVELS) == []
