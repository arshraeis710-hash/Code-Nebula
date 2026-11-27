
from pathlib import Path

import pytest

from backend.app.engine.scanner import discover_python_files
from backend.app.engine.parser import parse_python_file
from backend.app.engine.graph import build_dependency_graph


def analyze_project(project_root: Path):

    files = discover_python_files(project_root)

    parsed_modules = [
        parse_python_file(file_path, project_root)
        for file_path in files
    ]

    return build_dependency_graph(parsed_modules)


def test_builds_internal_dependencies_and_metrics(tmp_path: Path):

    (tmp_path / "app.py").write_text(
        "import core\n"
        "from utils import helper\n"
    )

    (tmp_path / "core.py").write_text(
        "import utils.helper\n"
    )

    utils = tmp_path / "utils"
    utils.mkdir()

    (utils / "__init__.py").write_text("")
    (utils / "helper.py").write_text(
        "def calculate():\n"
        "    return 10\n"
    )

    result = analyze_project(tmp_path)

    assert result.total_modules == 4
    assert result.total_dependencies == 4

    nodes = {
        node.module_name: node
        for node in result.nodes
    }

    assert nodes["app"].fan_out == 3

    assert nodes["core"].fan_in == 1

    assert nodes["utils"].fan_in == 1

    assert nodes["utils.helper"].fan_in == 2

    assert nodes["utils.helper"].function_count == 1

    assert nodes["app"].out_degree_centrality == 1.0


def test_resolves_relative_imports(tmp_path: Path):

    package = tmp_path / "pkg"
    package.mkdir()

    (package / "__init__.py").write_text(
        "from . import helper\n"
    )

    (package / "main.py").write_text(
        "from .utils import tool\n"
    )

    (package / "helper.py").write_text(
        "def help_function():\n"
        "    pass\n"
    )

    utils = package / "utils"
    utils.mkdir()

    (utils / "__init__.py").write_text("")
    (utils / "tool.py").write_text(
        "def tool_function():\n"
        "    pass\n"
    )

    result = analyze_project(tmp_path)

    edge_pairs = {
        (edge.source, edge.target)
        for edge in result.edges
    }

    assert ("pkg", "pkg.helper") in edge_pairs

    assert ("pkg.main", "pkg.utils") in edge_pairs

    assert ("pkg.main", "pkg.utils.tool") in edge_pairs


def test_detects_circular_dependencies(tmp_path: Path):

    (tmp_path / "a.py").write_text(
        "import b\n"
    )

    (tmp_path / "b.py").write_text(
        "from a import something\n"
    )

    (tmp_path / "independent.py").write_text(
        "value = 10\n"
    )

    (tmp_path / "self_import.py").write_text(
        "import self_import\n"
    )

    result = analyze_project(tmp_path)

    assert result.circular_components == (
        ("a", "b"),
        ("self_import",),
    )

    assert result.cyclic_module_count == 3

    nodes = {
        node.module_name: node
        for node in result.nodes
    }

    assert nodes["a"].is_in_cycle
    assert nodes["b"].is_in_cycle

    assert nodes["self_import"].self_dependency

    assert not nodes["independent"].is_in_cycle


def test_aggregates_repeated_imports(tmp_path: Path):

    (tmp_path / "a.py").write_text(
        "import b\n"
        "import b\n"
        "from b import value\n"
    )

    (tmp_path / "b.py").write_text(
        "value = 10\n"
    )

    result = analyze_project(tmp_path)

    assert result.total_dependencies == 1

    edge = result.edges[0]

    assert edge.source == "a"
    assert edge.target == "b"

    assert edge.import_count == 3

    assert edge.imported_names == (
        "b",
        "value",
    )

    assert edge.import_kinds == (
        "from",
        "import",
    )


def test_ignores_external_dependencies(tmp_path: Path):

    (tmp_path / "main.py").write_text(
        "import os\n"
        "import pathlib\n"
        "import numpy\n"
        "from collections import deque\n"
    )

    result = analyze_project(tmp_path)

    assert result.total_modules == 1
    assert result.total_dependencies == 0

    assert result.nodes[0].module_name == "main"

    assert result.weakly_connected_components == 1


def test_handles_empty_module_collection():

    result = build_dependency_graph([])

    assert result.total_modules == 0
    assert result.total_dependencies == 0

    assert result.nodes == ()
    assert result.edges == ()

    assert result.circular_components == ()

    assert result.weakly_connected_components == 0


def test_rejects_ambiguous_module_identifiers(tmp_path: Path):

    # Both files resolve to the dotted module name "foo".
    (tmp_path / "foo.py").write_text(
        "value = 1\n"
    )

    package = tmp_path / "foo"
    package.mkdir()

    (package / "__init__.py").write_text(
        "value = 2\n"
    )

    files = discover_python_files(tmp_path)

    parsed_modules = [
        parse_python_file(file_path, tmp_path)
        for file_path in files
    ]

    with pytest.raises(
        ValueError,
        match="Duplicate module identifier",
    ):
        build_dependency_graph(parsed_modules)
