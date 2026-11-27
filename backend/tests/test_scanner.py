
from pathlib import Path

import pytest

from backend.app.engine.scanner import discover_python_files


def test_discovers_python_files_and_ignores_unnecessary_directories(
    tmp_path: Path,
):
    # Create a sample project.
    (tmp_path / "main.py").write_text("print('Hello')")

    models = tmp_path / "models"
    models.mkdir()

    (models / "model.py").write_text("class Model: pass")

    # Create directories that should be ignored.
    venv = tmp_path / ".venv"
    venv.mkdir()

    (venv / "ignored.py").write_text("print('Ignore me')")

    cache = tmp_path / "__pycache__"
    cache.mkdir()

    (cache / "cached.py").write_text("print('Ignore me')")

    # Run scanner.
    result = discover_python_files(tmp_path)

    # Verify discovered files.
    relative_paths = {
        path.relative_to(tmp_path).as_posix()
        for path in result
    }

    assert relative_paths == {
        "main.py",
        "models/model.py",
    }


def test_raises_error_for_missing_directory(tmp_path: Path):

    missing_path = tmp_path / "does_not_exist"

    with pytest.raises(FileNotFoundError):
        discover_python_files(missing_path)


def test_raises_error_for_file_instead_of_directory(tmp_path: Path):

    file_path = tmp_path / "example.py"
    file_path.write_text("print('Hello')")

    with pytest.raises(NotADirectoryError):
        discover_python_files(file_path)


def test_rejects_empty_path():

    with pytest.raises(ValueError):
        discover_python_files("   ")
