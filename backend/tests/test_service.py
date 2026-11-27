
import json

from pathlib import Path

import pytest

from backend.app.service import analyze_project


def test_analyzes_complete_project_end_to_end(tmp_path: Path):

    # Main application module.
    (tmp_path / "main.py").write_text(
        "import utils\n"
        "from models.user import User\n"
        "\n"
        "def run():\n"
        "    return User(), utils.VALUE\n"
    )

    # Utility module.
    (tmp_path / "utils.py").write_text(
        "VALUE = 10\n"
    )

    # Package.
    models = tmp_path / "models"
    models.mkdir()

    (models / "__init__.py").write_text("")

    (models / "user.py").write_text(
        "from utils import VALUE\n"
        "\n"
        "class User:\n"
        "    def get_value(self):\n"
        "        return VALUE\n"
    )

    result = analyze_project(tmp_path)

    # Project summary.
    summary = result["summary"]

    assert summary["total_files_scanned"] == 4
    assert summary["parsed_files"] == 4
    assert summary["failed_files"] == 0

    assert summary["metrics_available_files"] == 4
    assert summary["total_functions"] == 2
    assert summary["total_classes"] == 1

    assert summary["total_import_statements"] == 3
    assert summary["total_dependencies"] == 3

    # Graph output.
    assert len(result["nodes"]) == 4
    assert len(result["edges"]) == 3

    node_ids = {
        node["id"]
        for node in result["nodes"]
    }

    assert node_ids == {
        "main",
        "utils",
        "models",
        "models.user",
    }

    # Module information.
    main_module = next(
        module
        for module in result["modules"]
        if module["module_name"] == "main"
    )

    assert main_module["metrics"] is not None
    assert len(main_module["functions"]) == 1

    assert (
        main_module["functions"][0][
            "cyclomatic_complexity"
        ] == 1
    )

    # Ensure the entire result can be serialized as JSON.
    json_result = json.dumps(result)

    assert isinstance(json_result, str)


def test_continues_analysis_when_a_file_has_syntax_errors(
    tmp_path: Path,
):

    (tmp_path / "good.py").write_text(
        "def working_function():\n"
        "    return 42\n"
    )

    (tmp_path / "broken.py").write_text(
        "def broken(\n"
        "    return 10\n"
    )

    result = analyze_project(tmp_path)

    summary = result["summary"]

    assert summary["total_files_scanned"] == 2

    assert summary["parsed_files"] == 1

    assert summary["failed_files"] == 1

    assert summary["files_with_issues"] == 1

    assert summary["metrics_available_files"] == 1

    assert len(result["modules"]) == 1

    assert result["modules"][0]["module_name"] == "good"

    assert len(result["issues"]) == 1

    issue = result["issues"][0]

    assert issue["path"] == "broken.py"
    assert issue["stage"] == "parsing"
    assert issue["error_type"] == "SyntaxError"


def test_handles_projects_without_python_files(tmp_path: Path):

    result = analyze_project(tmp_path)

    summary = result["summary"]

    assert summary["total_files_scanned"] == 0
    assert summary["parsed_files"] == 0
    assert summary["failed_files"] == 0

    assert summary["total_lines"] == 0
    assert summary["total_functions"] == 0
    assert summary["total_classes"] == 0

    assert summary["total_dependencies"] == 0

    assert result["modules"] == []
    assert result["nodes"] == []
    assert result["edges"] == []
    assert result["issues"] == []


def test_rejects_missing_project_directory(tmp_path: Path):

    missing_path = tmp_path / "missing_project"

    with pytest.raises(FileNotFoundError):
        analyze_project(missing_path)


def test_rejects_file_instead_of_project_directory(
    tmp_path: Path,
):

    file_path = tmp_path / "main.py"

    file_path.write_text("print('Hello')")

    with pytest.raises(NotADirectoryError):
        analyze_project(file_path)
