"""No module of the backend imports itself through others. Python runs the lines of a module only once, so such a circle
works or fails with whichever module comes first, and no type check sees it: the app would not start."""

import ast
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

import pytest

import lyrveil

PACKAGE = Path(lyrveil.__file__).parent


def _imports() -> dict[str, set[str]]:
    """Returns, for each module, the modules that it imports when it is loaded."""
    paths = {
        ".".join(path.relative_to(PACKAGE.parent).with_suffix("").parts).removesuffix(".__init__"): path
        for path in PACKAGE.rglob("*.py")
    }
    graph: dict[str, set[str]] = {}
    for name, path in paths.items():
        found: set[str] = set()
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.ImportFrom) and node.module is not None:
                inner = {f"{node.module}.{alias.name}" for alias in node.names}
                found |= (inner & paths.keys()) or ({node.module} & paths.keys())
            elif isinstance(node, ast.Import):
                found |= {alias.name for alias in node.names} & paths.keys()
        graph[name] = found - {name}
    return graph


def test_no_module_imports_itself_through_others() -> None:
    graph = _imports()
    assert "lyrveil.persistence" in {name.rpartition(".")[0] for name in graph["lyrveil.services.chat_inference"]}
    try:
        TopologicalSorter(graph).prepare()
    except CycleError as error:
        pytest.fail(" -> ".join(error.args[1]))
