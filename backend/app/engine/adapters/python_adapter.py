
from dataclasses import asdict
from pathlib import Path

from backend.app.engine.adapters.base import BaseLanguageAdapter
from backend.app.engine.source_models import (
    DependencyReference,
    FileAnalysis,
    SourceFile,
    SourceSymbol,
)
from backend.app.engine.parser import parse_python_file
from backend.app.engine.metrics import calculate_module_metrics


class PythonAdapter(BaseLanguageAdapter):
    """Adapts the existing Python parser and metrics engine."""

    def __init__(self, project_root: str | Path) -> None:
        self.project_root = Path(project_root).expanduser().resolve()

        if not self.project_root.is_dir():
            raise NotADirectoryError(
                f"Project root is not a directory: {self.project_root}"
            )

    @property
    def language(self) -> str:
        return "python"

    def analyze(self, source: SourceFile) -> FileAnalysis:
        """Analyze a Python file using the existing AST pipeline."""

        if source.language.casefold() != self.language:
            raise ValueError(
                f"PythonAdapter cannot analyze: {source.language}"
            )

        parsed = parse_python_file(
            source.path,
            self.project_root,
        )

        module_metrics = calculate_module_metrics(parsed)

        # Match existing function metrics to their definitions.
        function_metrics = {
            (metric.qualified_name, metric.line): metric
            for metric in module_metrics.function_metrics
        }

        symbols = []

        for function in parsed.functions:
            metric = function_metrics.get(
                (function.qualified_name, function.line)
            )

            symbols.append(
                SourceSymbol(
                    name=function.name,
                    kind="function",
                    qualified_name=function.qualified_name,
                    line=function.line,
                    end_line=function.end_line,
                    complexity=(
                        metric.cyclomatic_complexity
                        if metric is not None
                        else None
                    ),
                    metadata={
                        "argument_count": function.argument_count,
                        "is_async": function.is_async,
                        "is_method": function.is_method,
                        "is_nested": function.is_nested,
                        "decorators": list(function.decorators),
                    },
                )
            )

        for class_info in parsed.classes:
            symbols.append(
                SourceSymbol(
                    name=class_info.name,
                    kind="class",
                    qualified_name=class_info.qualified_name,
                    line=class_info.line,
                    end_line=class_info.end_line,
                    metadata={
                        "bases": list(class_info.bases),
                        "decorators": list(class_info.decorators),
                    },
                )
            )

        dependencies = []

        for reference in parsed.imports:
            if reference.kind == "import":
                target = reference.module
            else:
                target = ("." * reference.level) + reference.module

                if not target:
                    target = "." * reference.level

            dependencies.append(
                DependencyReference(
                    target=target,
                    kind=f"python_{reference.kind}",
                    is_code_dependency=True,
                )
            )

        return FileAnalysis(
            source=source,
            dependencies=dependencies,
            symbols=symbols,
            metrics=asdict(module_metrics),
            metadata={
                "module_name": parsed.module_name,
                "imports": [
                    {
                        "module": reference.module,
                        "names": list(reference.names),
                        "aliases": list(reference.aliases),
                        "level": reference.level,
                        "kind": reference.kind,
                    }
                    for reference in parsed.imports
                ],
            },
        )
