
import os
from pathlib import Path


IGNORED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    ".nox",
    "build",
    "dist",
    "site-packages",
}

SUPPORTED_EXTENSIONS = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".css": "css",
    ".html": "html",
    ".htm": "html",
}


def _validate_project_path(project_path: str | Path) -> Path:
    """Validate and resolve a project directory."""

    if isinstance(project_path, str) and not project_path.strip():
        raise ValueError("Project path cannot be empty.")

    root = Path(project_path).expanduser()

    if not root.exists():
        raise FileNotFoundError(
            f"Project directory does not exist: {root}"
        )

    if not root.is_dir():
        raise NotADirectoryError(
            f"Provided path is not a directory: {root}"
        )

    return root.resolve()


def discover_source_files(project_path: str | Path) -> list[Path]:
    """
    Discover supported source files recursively.

    Supports Python, JavaScript, CSS, and HTML.
    Excludes ignored directories and symbolic links.
    """

    root = _validate_project_path(project_path)
    discovered_files = []

    def handle_walk_error(error: OSError) -> None:
        raise error

    for current_dir, directory_names, file_names in os.walk(
        root,
        topdown=True,
        followlinks=False,
        onerror=handle_walk_error,
    ):
        current_path = Path(current_dir)

        directory_names[:] = [
            name
            for name in directory_names
            if (
                name.casefold() not in IGNORED_DIRECTORIES
                and not (current_path / name).is_symlink()
            )
        ]

        for file_name in file_names:
            file_path = current_path / file_name

            if file_path.suffix.casefold() not in SUPPORTED_EXTENSIONS:
                continue

            if file_path.is_symlink():
                continue

            discovered_files.append(file_path)

    return sorted(
        discovered_files,
        key=lambda path: path.relative_to(root).as_posix().casefold(),
    )


def discover_python_files(project_path: str | Path) -> list[Path]:
    """
    Preserve the original Python-only discovery interface.
    """

    return [
        path
        for path in discover_source_files(project_path)
        if path.suffix.casefold() == ".py"
    ]


def detect_language(file_path: str | Path) -> str | None:
    """Return the supported language for a file extension."""

    return SUPPORTED_EXTENSIONS.get(Path(file_path).suffix.casefold())
