
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from .engine.scanner import discover_source_files, detect_language
from .engine.source_models import SourceFile, FileAnalysis
from .engine.graph import build_dependency_graph
from .engine.adapters.registry import AdapterRegistry
from .engine.adapters.python_adapter import PythonAdapter
from .engine.adapters.javascript_adapter import JavaScriptAdapter
from .engine.adapters.css_adapter import CSSAdapter
from .engine.adapters.html_adapter import HTMLAdapter


# =========================================================
# ERROR REPORTING
# =========================================================

def _create_issue(
    file_path: Path,
    project_root: Path,
    stage: str,
    error: Exception | str,
) -> dict[str, Any]:

    try:
        relative_path = file_path.relative_to(
            project_root
        ).as_posix()
    except ValueError:
        relative_path = file_path.name

    return {
        "path": relative_path,
        "stage": stage,
        "error_type": (
            type(error).__name__
            if isinstance(error, Exception)
            else "AnalysisIssue"
        ),
        "message": str(error),
        "line": getattr(error, "lineno", None),
    }


# =========================================================
# LANGUAGE ADAPTER REGISTRY
# =========================================================

def _create_adapter_registry(
    project_root: Path,
) -> AdapterRegistry:

    registry = AdapterRegistry()

    registry.register(PythonAdapter(project_root))
    registry.register(JavaScriptAdapter(project_root))
    registry.register(CSSAdapter(project_root))
    registry.register(HTMLAdapter(project_root))

    return registry


# =========================================================
# METRIC NORMALIZATION
# =========================================================

def _get_numeric_metric(
    metrics: dict[str, Any],
    metric_name: str,
) -> int | float | None:

    value = metrics.get(metric_name)

    if isinstance(value, bool):
        return None

    if isinstance(value, (int, float)):
        return value

    return None


def _normalize_metrics(
    analysis: FileAnalysis,
) -> dict[str, Any]:

    metrics = dict(analysis.metrics or {})

    function_symbols = [
        symbol
        for symbol in analysis.symbols
        if symbol.kind == "function"
    ]

    class_symbols = [
        symbol
        for symbol in analysis.symbols
        if symbol.kind == "class"
    ]

    complexities = [
        symbol.complexity
        for symbol in function_symbols
        if (
            isinstance(symbol.complexity, (int, float))
            and not isinstance(symbol.complexity, bool)
        )
    ]

    if "function_count" not in metrics:
        metrics["function_count"] = metrics.get(
            "total_functions",
            len(function_symbols),
        )

    if "class_count" not in metrics:
        metrics["class_count"] = metrics.get(
            "total_classes",
            len(class_symbols),
        )

    if _get_numeric_metric(
        metrics,
        "max_function_complexity",
    ) is None:

        metrics["max_function_complexity"] = (
            max(complexities)
            if complexities
            else None
        )

    if _get_numeric_metric(
        metrics,
        "average_function_complexity",
    ) is None:

        existing_average = _get_numeric_metric(
            metrics,
            "average_complexity",
        )

        if existing_average is not None:
            metrics["average_function_complexity"] = existing_average

        elif complexities:
            metrics["average_function_complexity"] = (
                sum(complexities) / len(complexities)
            )

        else:
            metrics["average_function_complexity"] = None

    metrics["symbol_count"] = len(analysis.symbols)

    return metrics


# =========================================================
# MODULE SERIALIZATION
# =========================================================

def _serialize_module(
    analysis: FileAnalysis,
) -> dict[str, Any]:

    source = analysis.source
    metadata = analysis.metadata

    module_name = (
        metadata.get("module_name")
        or f"{source.language}:{source.relative_path}"
    )

    metrics = _normalize_metrics(analysis)

    imports = metadata.get("imports")

    if not isinstance(imports, list) or (
        not imports and analysis.dependencies
    ):

        imports = [
            {
                "module": dependency.target,
                "kind": dependency.kind,
                "line": dependency.line,
                "names": [],
            }
            for dependency in analysis.dependencies
            if dependency.is_code_dependency
        ]

    # Preserve the original Python complexity field for compatibility
    # while also keeping the shared SourceSymbol complexity field.
    functions = []

    for symbol in analysis.symbols:
        if symbol.kind != "function":
            continue

        function_data = asdict(symbol)

        function_data["cyclomatic_complexity"] = (
            symbol.complexity
        )

        functions.append(function_data)

    classes = [
        asdict(symbol)
        for symbol in analysis.symbols
        if symbol.kind == "class"
    ]

    return {
        "module_name": module_name,
        "path": source.relative_path,
        "label": Path(source.relative_path).name,
        "language": source.language,
        "imports": imports,
        "classes": classes,
        "functions": functions,
        "symbols": [
            asdict(symbol)
            for symbol in analysis.symbols
        ],
        "symbol_count": len(analysis.symbols),
        "metrics": metrics,
        "issues": analysis.issues,
        "metadata": metadata,
    }


# =========================================================
# GRAPH SERIALIZATION
# =========================================================

def _serialize_graph(
    graph_analysis: Any,
    metrics_by_module: dict[str, dict[str, Any]],
) -> dict[str, Any]:

    nodes = []

    for node in graph_analysis.nodes:
        node_data = asdict(node)
        node_data["id"] = node.module_name

        module_metrics = metrics_by_module.get(
            node.module_name
        )

        if module_metrics is not None:

            node_data["total_lines"] = module_metrics.get(
                "total_lines"
            )

            node_data["code_lines"] = module_metrics.get(
                "code_lines"
            )

            node_data["max_function_complexity"] = (
                module_metrics.get("max_function_complexity")
            )

            node_data["average_function_complexity"] = (
                module_metrics.get("average_function_complexity")
            )

            node_data["function_count"] = module_metrics.get(
                "function_count"
            )

            node_data["class_count"] = module_metrics.get(
                "class_count"
            )

            node_data["symbol_count"] = module_metrics.get(
                "symbol_count"
            )

        else:

            node_data["total_lines"] = None
            node_data["code_lines"] = None
            node_data["max_function_complexity"] = None
            node_data["average_function_complexity"] = None
            node_data["function_count"] = None
            node_data["class_count"] = None
            node_data["symbol_count"] = None

        nodes.append(node_data)

    edges = [
        asdict(edge)
        for edge in graph_analysis.edges
    ]

    resource_edges = [
        asdict(edge)
        for edge in getattr(graph_analysis, "resource_edges", [])
    ]

    return {
        "nodes": nodes,
        "edges": edges,
        "resource_edges": resource_edges,
        "circular_dependencies": [
            list(component)
            for component in graph_analysis.circular_components
        ],
    }


# =========================================================
# METRIC AGGREGATION HELPERS
# =========================================================

def _sum_metric(
    analyses: list[FileAnalysis],
    metric_name: str,
) -> int | float | None:

    if not analyses:
        return 0

    total: int | float = 0

    for analysis in analyses:

        value = _get_numeric_metric(
            analysis.metrics,
            metric_name,
        )

        if value is None:
            return None

        total += value

    if isinstance(total, float) and total.is_integer():
        return int(total)

    return total


def _count_symbols(
    analyses: list[FileAnalysis],
    symbol_kind: str,
) -> int:

    return sum(
        1
        for analysis in analyses
        for symbol in analysis.symbols
        if symbol.kind == symbol_kind
    )


def _count_import_statements(
    analyses: list[FileAnalysis],
) -> int:

    total = 0

    for analysis in analyses:

        imports = analysis.metadata.get("imports")

        if isinstance(imports, list) and imports:
            total += len(imports)
            continue

        total += sum(
            1
            for dependency in analysis.dependencies
            if dependency.is_code_dependency
        )

    return total


def _count_code_dependency_references(
    analyses: list[FileAnalysis],
) -> int:

    return sum(
        1
        for analysis in analyses
        for dependency in analysis.dependencies
        if dependency.is_code_dependency
    )


def _count_imported_names(
    analyses: list[FileAnalysis],
) -> int:

    total = 0

    for analysis in analyses:

        imports = analysis.metadata.get("imports", [])

        if not isinstance(imports, list):
            continue

        for reference in imports:

            if isinstance(reference, dict):
                names = reference.get("names", [])

                if isinstance(names, list):
                    total += len(names)

    return total


def _has_complete_imported_name_data(
    analyses: list[FileAnalysis],
) -> bool:

    for analysis in analyses:

        if analysis.source.language != "javascript":
            continue

        if any(
            dependency.is_code_dependency
            for dependency in analysis.dependencies
        ):
            return False

    return True


def _has_usable_metrics(
    analysis: FileAnalysis,
) -> bool:

    metrics = analysis.metrics or {}

    if metrics.get("metrics_available") is False:
        return False

    return any(
        value is not None
        for key, value in metrics.items()
        if key != "metrics_available"
    )


def _build_metric_coverage(
    analyses: list[FileAnalysis],
) -> dict[str, dict[str, int]]:

    metric_names = (
        "total_lines",
        "code_lines",
        "comment_lines",
        "blank_lines",
        "max_function_complexity",
        "average_function_complexity",
    )

    coverage = {}

    for metric_name in metric_names:

        available_files = sum(
            1
            for analysis in analyses
            if _get_numeric_metric(
                _normalize_metrics(analysis),
                metric_name,
            ) is not None
        )

        coverage[metric_name] = {
            "available_files": available_files,
            "total_files": len(analyses),
        }

    return coverage


# =========================================================
# MAIN PROJECT ANALYSIS PIPELINE
# =========================================================

def analyze_project(
    project_path: str | Path,
) -> dict[str, Any]:

    root = Path(project_path).expanduser().resolve()

    if not root.exists():
        raise FileNotFoundError(
            f"Project directory does not exist: {root}"
        )

    if not root.is_dir():
        raise NotADirectoryError(
            f"Provided path is not a directory: {root}"
        )

    # -----------------------------------------------------
    # 1. DISCOVER SOURCE FILES
    # -----------------------------------------------------

    source_files = discover_source_files(root)
    registry = _create_adapter_registry(root)

    analyses: list[FileAnalysis] = []
    issues: list[dict[str, Any]] = []

    failed_files = 0

    # -----------------------------------------------------
    # 2. DETECT LANGUAGE AND ANALYZE FILES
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
    # 3. CONSTRUCT UNIFIED DEPENDENCY GRAPH
    # -----------------------------------------------------

    graph_analysis = build_dependency_graph(analyses)

    # -----------------------------------------------------
    # 4. PREPARE METRICS BY MODULE
    # -----------------------------------------------------

    metrics_by_module: dict[str, dict[str, Any]] = {}

    for analysis in analyses:

        module_name = (
            analysis.metadata.get("module_name")
            or f"{analysis.source.language}:"
               f"{analysis.source.relative_path}"
        )

        metrics_by_module[module_name] = _normalize_metrics(
            analysis
        )

    # -----------------------------------------------------
    # 5. SERIALIZE MODULE INFORMATION
    # -----------------------------------------------------

    modules = [
        _serialize_module(analysis)
        for analysis in analyses
    ]

    # -----------------------------------------------------
    # 6. SERIALIZE GRAPH INFORMATION
    # -----------------------------------------------------

    graph_data = _serialize_graph(
        graph_analysis,
        metrics_by_module,
    )

    # -----------------------------------------------------
    # 7. CALCULATE PROJECT SUMMARY
    # -----------------------------------------------------

    available_metrics = [
        analysis
        for analysis in analyses
        if _has_usable_metrics(analysis)
    ]

    metrics_failed_files = (
        len(analyses) - len(available_metrics)
    )

    unique_issue_paths = {
        issue["path"]
        for issue in issues
    }

    languages = sorted({
        analysis.source.language
        for analysis in analyses
    })

    language_file_counts: dict[str, int] = {}

    for analysis in analyses:

        language = analysis.source.language

        language_file_counts[language] = (
            language_file_counts.get(language, 0) + 1
        )

    imported_names_complete = (
        _has_complete_imported_name_data(analyses)
    )

    summary = {

        # Original summary fields retained.
        "total_files_scanned": len(source_files),

        "parsed_files": len(analyses),

        "failed_files": failed_files,

        "files_with_issues": len(unique_issue_paths),

        "metrics_available_files": len(available_metrics),

        "metrics_failed_files": metrics_failed_files,

        "total_lines": _sum_metric(
            analyses,
            "total_lines",
        ),

        "code_lines": _sum_metric(
            analyses,
            "code_lines",
        ),

        "comment_lines": _sum_metric(
            analyses,
            "comment_lines",
        ),

        "blank_lines": _sum_metric(
            analyses,
            "blank_lines",
        ),

        "total_functions": _count_symbols(
            analyses,
            "function",
        ),

        "total_classes": _count_symbols(
            analyses,
            "class",
        ),

        "total_import_statements": _count_import_statements(
            analyses
        ),

        "total_imported_names": (
            _count_imported_names(analyses)
            if imported_names_complete
            else None
        ),

        "total_dependencies": graph_analysis.total_dependencies,

        "circular_dependency_groups": len(
            graph_analysis.circular_components
        ),

        "modules_in_cycles": graph_analysis.cyclic_module_count,

        "weakly_connected_components": (
            graph_analysis.weakly_connected_components
        ),

        # Multi-language fields.
        "analyzed_files": len(analyses),

        "total_modules": graph_analysis.total_modules,

        "total_symbols": sum(
            len(analysis.symbols)
            for analysis in analyses
        ),

        "total_code_dependency_references": (
            _count_code_dependency_references(analyses)
        ),

        "total_resource_references": len(
            graph_analysis.resource_edges
        ),

        "languages": languages,

        "language_file_counts": language_file_counts,

        "imported_names_complete": imported_names_complete,

        "metric_coverage": _build_metric_coverage(analyses),
    }

    # -----------------------------------------------------
    # 8. RETURN COMPLETE ANALYSIS
    # -----------------------------------------------------

    return {
        "project_name": root.name,
        "project_path": str(root),

        "summary": summary,

        "modules": modules,

        "nodes": graph_data["nodes"],

        "edges": graph_data["edges"],

        "resource_edges": graph_data["resource_edges"],

        "circular_dependencies": (
            graph_data["circular_dependencies"]
        ),

        "issues": issues,
    }
