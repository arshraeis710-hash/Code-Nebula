
import json

from pathlib import Path

import pytest

from backend.app.impact_service import analyze_project_impact


@pytest.fixture
def sample_project(tmp_path: Path):

    files = {
        "core.py": "VALUE = 10\n",

        "api.py": "import core\n",

        "service.py": "import core\n",

        "ui.py": "import service\n",

        "dashboard.py": "import ui\n",

        "independent.py": "value = 100\n",
    }

    for filename, source in files.items():
        (tmp_path / filename).write_text(source)

    return tmp_path


def test_analyzes_project_impact_end_to_end(
    sample_project,
):

    result = analyze_project_impact(
        sample_project,
        "core",
    )

    summary = result["summary"]

    assert result["selected_module"] == "core"

    assert summary["total_modules"] == 6

    assert summary["direct_dependents"] == 2

    assert summary["transitive_dependents"] == 2

    assert summary["total_affected_modules"] == 4

    assert summary["blast_radius_percentage"] == 80.0

    assert result["files_scanned"] == 6

    assert result["files_parsed"] == 6

    assert result["parsing_issues"] == []


def test_returns_correct_affected_modules(
    sample_project,
):

    result = analyze_project_impact(
        sample_project,
        "core",
    )

    affected = {
        module["module_name"]: module
        for module in result["affected_modules"]
    }

    assert affected["api"]["relationship"] == "direct"

    assert affected["service"]["relationship"] == "direct"

    assert affected["ui"]["relationship"] == "transitive"

    assert affected["dashboard"]["dependency_distance"] == 3

    assert "independent" not in affected


def test_continues_when_a_file_has_syntax_errors(
    sample_project,
):

    broken_file = sample_project / "broken.py"

    broken_file.write_text(
        "def broken(\n"
        "    return 10\n"
    )

    result = analyze_project_impact(
        sample_project,
        "core",
    )

    assert result["files_scanned"] == 7

    assert result["files_parsed"] == 6

    assert len(result["parsing_issues"]) == 1

    assert result["parsing_issues"][0]["path"] == "broken.py"


def test_handles_missing_project_directory(
    tmp_path: Path,
):

    with pytest.raises(FileNotFoundError):

        analyze_project_impact(
            tmp_path / "missing",
            "core",
        )


def test_rejects_file_instead_of_project_directory(
    tmp_path: Path,
):

    source = tmp_path / "main.py"
    source.write_text("value = 10")

    with pytest.raises(NotADirectoryError):

        analyze_project_impact(
            source,
            "main",
        )


def test_rejects_unknown_module(
    sample_project,
):

    with pytest.raises(
        ValueError,
        match="was not found",
    ):

        analyze_project_impact(
            sample_project,
            "unknown_module",
        )


def test_rejects_empty_module_name(
    sample_project,
):

    with pytest.raises(
        ValueError,
        match="cannot be empty",
    ):

        analyze_project_impact(
            sample_project,
            "   ",
        )


def test_result_is_json_serializable(
    sample_project,
):

    result = analyze_project_impact(
        sample_project,
        "core",
    )

    serialized = json.dumps(result)

    assert isinstance(serialized, str)
