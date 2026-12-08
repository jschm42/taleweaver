"""Layer boundaries: the domain packages must not import the HTTP layer (``backend.api``).

``backend/engine``, ``backend/core``, ``backend/models`` and ``backend/schemas`` hold the
domain logic; routes depend on them, never the other way round. Imports that still cross
the boundary while the turn pipeline moves out of ``backend/api/routes/adventures`` are
listed in ``KNOWN_API_IMPORTS``. The list may only shrink: a new crossing fails, and so
does an entry that no longer exists (remove it when you resolve one).
"""

from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DOMAIN_PACKAGES = ("backend/engine", "backend/core", "backend/models", "backend/schemas")
API_PREFIX = "backend.api"

# (importing file, imported module) pairs that still cross the boundary.
KNOWN_API_IMPORTS: frozenset[tuple[str, str]] = frozenset(
    {
        (
            "backend/engine/adventures/adventure_importer.py",
            "backend.api.routes.adventures.logic",
        ),
        (
            "backend/engine/adventures/adventure_updates.py",
            "backend.api.routes.adventures.logic",
        ),
        (
            "backend/engine/debug_commands/navigation_commands.py",
            "backend.api.routes.adventures.logic",
        ),
        (
            "backend/engine/debug_commands/world_commands.py",
            "backend.api.routes.adventures.logic",
        ),
        (
            "backend/engine/interaction/script_item_apply.py",
            "backend.api.routes.adventures.logic",
        ),
        (
            "backend/engine/interaction/trigger_service.py",
            "backend.api.routes.adventures.dynamic_teleport",
        ),
        (
            "backend/engine/interaction/trigger_service.py",
            "backend.api.routes.adventures.sequence_progress",
        ),
        (
            "backend/engine/interaction/trigger_service.py",
            "backend.api.routes.adventures.session_adventure",
        ),
        ("backend/engine/party/follow.py", "backend.api.routes.adventures.logic"),
        ("backend/engine/party/follow.py", "backend.api.routes.adventures.session_adventure"),
        (
            "backend/engine/sessions/scene_entry.py",
            "backend.api.routes.adventures.session_adventure",
        ),
        (
            "backend/engine/world/dynamic_cluster_architect.py",
            "backend.api.routes.adventures.turn_context_helpers",
        ),
        (
            "backend/engine/world/dynamic_scene_generator.py",
            "backend.api.routes.adventures.turn_context_helpers",
        ),
    }
)


def _imported_modules(tree: ast.AST) -> set[str]:
    """Every module an AST imports, including imports inside functions and TYPE_CHECKING."""
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.add(node.module)
    return modules


def _api_imports() -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for package in DOMAIN_PACKAGES:
        for path in sorted((REPO_ROOT / package).rglob("*.py")):
            rel = path.relative_to(REPO_ROOT).as_posix()
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
            found.update(
                (rel, module)
                for module in _imported_modules(tree)
                if module == API_PREFIX or module.startswith(API_PREFIX + ".")
            )
    return found


def test_domain_packages_do_not_import_the_api_layer():
    # Arrange
    found = _api_imports()

    # Act
    new = sorted(found - KNOWN_API_IMPORTS)

    # Assert
    assert not new, (
        "Domain code imports the HTTP layer. Move the needed code into backend/engine "
        f"(or pass it in) instead: {new}"
    )


def test_known_api_imports_are_still_present():
    # Arrange
    found = _api_imports()

    # Act
    resolved = sorted(KNOWN_API_IMPORTS - found)

    # Assert
    assert not resolved, f"Remove resolved entries from KNOWN_API_IMPORTS: {resolved}"


def test_turn_package_is_free_of_api_imports():
    # Arrange
    found = _api_imports()

    # Act
    turn_crossings = sorted(f for f, _m in found if f.startswith("backend/engine/turn/"))

    # Assert
    assert not turn_crossings
