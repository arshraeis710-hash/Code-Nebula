
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from .engine.scanner import discover_source_files, detect_language
from .engine.source_models import SourceFile, FileAnalysis
from .engine.graph import build_dependency_graph
from .engine.impact import analyze_change_impact
from .service import _create_adapter_registry, _create_issue


# =========================================================
# IMPACT RESULT SERIALIZATION
# =========================================================

def _serialize_affected_module(
    module: Any,
) -> dict[str, Any]:
    """Convert an impacted module into a serializable dictionary."""

    return asdict(module)


# =========================================================
# PROJECT CHANGE IMPACT ANALYSIS
# =========================================================

def analyze_project_impact(
    project_path: str | Path,
    module_name: str,
) -> dict[str, Any]:
    """
    Analyze the potential impact of changing a selected source module.

    Supports Python, JavaScript, CSS and HTML.

    Resource references are excluded from change impact analysis.
    Recoverable file-level failures are included in parsing_issues.
    """

    root = Path(project_path).expanduser().resolve()

    if not root.exists():
        raise FileNotFoundError(
            f"Project directory does not exist: {root}"
        )

    if not root.is_dir():
        raise NotADirectoryError(
            f"Provided path is not a directory: {root}"
        )

    if not isinstance(module_name, str) or not module_name.strip():
        raise ValueError(
            "Module name cannot be empty."
        )

    module_name = module_name.strip()

    # -----------------------------------------------------
    # 1. DISCOVER SOURCE FILES
    # -----------------------------------------------------

    source_files = discover_source_files(root)
    registry = _create_adapter_registry(root)

    analyses: list[FileAnalysis] = []
    issues: list[dict[str, Any]] = []

    failed_files = 0

    # -----------------------------------------------------
    # 2. ANALYZE SUPPORTED SOURCE FILES
    # -----------------------------------------------------

    for file_path in source_files:

        language = detect_language(file_path)

        if language is None:
            continue

        if not registry.supports(language):
            continue

        try:
            source_code = file_path.read_text(
                encoding="utf-8",
                errors="replace",
            )

        except (OSError, UnicodeError) as error:

            issues.append(
                _create_issue(
                    file_path,
                    root,
                    "reading",
                    error,
                )
            )

            failed_files += 1
            continue

        source = SourceFile(
            path=file_path,
            relative_path=file_path.relative_to(
                root
            ).as_posix(),
            language=language,
            source_code=source_code,
        )

        try:
            adapter = registry.get(language)
            analysis = adapter.analyze(source)

        except SyntaxError as error:

            issues.append(
                _create_issue(
                    file_path,
                    root,
                    "parsing",
                    error,
                )
            )

            failed_files += 1
            continue

        except Exception as error:

            issues.append(
                _create_issue(
                    file_path,
                    root,
                    "analysis",
                    error,
                )
            )

            failed_files += 1
            continue

        analyses.append(analysis)

        for message in analysis.issues:

            issues.append(
                _create_issue(
                    file_path,
                    root,
                    "parsing",
                    message,
                )
            )

    # -----------------------------------------------------
    # 3. BUILD UNIFIED CODE DEPENDENCY GRAPH
    # -----------------------------------------------------

    graph_analysis = build_dependency_graph(analyses)

    # -----------------------------------------------------
    # 4. RUN CHANGE IMPACT ENGINE
    # -----------------------------------------------------

    impact_result = analyze_change_impact(
        graph_analysis,
        module_name,
    )

    # -----------------------------------------------------
    # 5. SERIALIZE AFFECTED MODULES
    # -----------------------------------------------------

    affected_modules = [
        _serialize_affected_module(module)
        for module in impact_result.affected_modules
    ]

    # -----------------------------------------------------
    # 6. GET CIRCULAR DEPENDENCY INFORMATION
    # -----------------------------------------------------

    circular_component = list(
        impact_result.related_circular_component
    )

    # -----------------------------------------------------
    # 7. BUILD IMPACT SUMMARY
    # -----------------------------------------------------

    summary = {
        "total_modules": impact_result.total_modules,

        "direct_dependents": impact_result.direct_dependents,

        "transitive_dependents": impact_result.transitive_dependents,

        "total_affected_modules": (
            impact_result.total_affected_modules
        ),

        "blast_radius_percentage": (
            impact_result.blast_radius_percentage
        ),

        "selected_module_in_cycle": (
            impact_result.selected_module_in_cycle
        ),
    }

    # -----------------------------------------------------
    # 8. RETURN COMPLETE IMPACT REPORT
    # -----------------------------------------------------

    return {
        "selected_module": impact_result.selected_module,

        "summary": summary,

        "circular_dependency_component": circular_component,

        "affected_modules": affected_modules,

        "parsing_issues": issues,

        "files_scanned": len(source_files),

        "files_parsed": len(analyses),

        "files_failed": failed_files,
    }
