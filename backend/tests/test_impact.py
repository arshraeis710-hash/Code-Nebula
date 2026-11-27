
from pathlib import Path

import pytest

from backend.app.engine.scanner import discover_python_files
from backend.app.engine.parser import parse_python_file
from backend.app.engine.graph import build_dependency_graph
from backend.app.engine.impact import analyze_change_impact


def build_test_graph(project_root: Path):

    files = discover_python_files(project_root)

    modules = [
        parse_python_file(file_path, project_root)
        for file_path in files
    ]

    return build_dependency_graph(modules)


@pytest.fixture
def dependency_project(tmp_path: Path):

    files = {
        "core.py": "VALUE = 10\n",

        "api.py": (
            "import core\n"
        ),

        "service.py": (
            "import core\n"
        ),

        "ui.py": (
            "import service\n"
        ),

        "worker.py": (
            "import service\n"
        ),

        "dashboard.py": (
            "import ui\n"
        ),

        "orphan.py": (
            "value = 100\n"
        ),
    }

    for filename, content in files.items():

        (tmp_path / filename).write_text(content)

    return tmp_path


def test_detects_direct_and_transitive_dependents(
    dependency_project,
):

    graph = build_test_graph(dependency_project)

    result = analyze_change_impact(
        graph,
        "core",
    )

    assert result.selected_module == "core"

    assert result.direct_dependents == 2

    assert result.transitive_dependents == 3

    assert result.total_affected_modules == 5

    assert result.total_modules == 7

    assert result.blast_radius_percentage == 83.33

    assert result.selected_module_in_cycle is False


def test_calculates_correct_dependency_distances(
    dependency_project,
):

    graph = build_test_graph(dependency_project)

    result = analyze_change_impact(
        graph,
        "core",
    )

    distances = {
        module.module_name: module.dependency_distance
        for module in result.affected_modules
    }

    assert distances["api"] == 1

    assert distances["service"] == 1

    assert distances["ui"] == 2

    assert distances["worker"] == 2

    assert distances["dashboard"] == 3

    assert "orphan" not in distances

    assert "core" not in distances


def test_prioritizes_direct_dependents(
    dependency_project,
):

    graph = build_test_graph(dependency_project)

    result = analyze_change_impact(
        graph,
        "core",
    )

    assert len(result.affected_modules) == 5

    first_two = result.affected_modules[:2]

    assert all(
        module.relationship == "direct"
        for module in first_two
    )

    assert [
        module.priority_rank
        for module in result.affected_modules
    ] == [1, 2, 3, 4, 5]


def test_handles_modules_without_dependents(
    dependency_project,
):

    graph = build_test_graph(dependency_project)

    result = analyze_change_impact(
        graph,
        "orphan",
    )

    assert result.direct_dependents == 0

    assert result.transitive_dependents == 0

    assert result.total_affected_modules == 0

    assert result.blast_radius_percentage == 0.0

    assert result.affected_modules == ()


def test_detects_circular_dependency_involvement(
    tmp_path: Path,
):

    (tmp_path / "a.py").write_text(
        "import b\n"
    )

    (tmp_path / "b.py").write_text(
        "import a\n"
    )

    (tmp_path / "service.py").write_text(
        "import a\n"
    )

    graph = build_test_graph(tmp_path)

    result = analyze_change_impact(
        graph,
        "a",
    )

    assert result.selected_module_in_cycle is True

    assert result.related_circular_component == (
        "a",
        "b",
    )

    assert result.direct_dependents == 2


def test_rejects_unknown_module(
    dependency_project,
):

    graph = build_test_graph(dependency_project)

    with pytest.raises(
        ValueError,
        match="was not found",
    ):

        analyze_change_impact(
            graph,
            "does_not_exist",
        )


@pytest.mark.parametrize(
    "module_name",
    [
        "",
        "   ",
    ],
)
def test_rejects_empty_module_names(
    dependency_project,
    module_name,
):

    graph = build_test_graph(dependency_project)

    with pytest.raises(
        ValueError,
        match="cannot be empty",
    ):

        analyze_change_impact(
            graph,
            module_name,
        )
