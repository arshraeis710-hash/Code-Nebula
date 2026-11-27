
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class SourceFile:
    """Common representation of a discovered source file."""

    path: Path
    relative_path: str
    language: str
    source_code: str


@dataclass
class DependencyReference:
    """A dependency or resource reference found in a source file."""

    target: str
    kind: str
    line: int | None = None
    is_code_dependency: bool = True
    resolved_path: Path | None = None
    target_id: str | None = None


@dataclass
class SourceSymbol:
    """A function, class, selector, or other language-specific symbol."""

    name: str
    kind: str
    qualified_name: str | None = None
    line: int | None = None
    end_line: int | None = None
    complexity: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class FileAnalysis:
    """Unified analysis result returned by every language adapter."""

    source: SourceFile
    dependencies: list[DependencyReference] = field(default_factory=list)
    symbols: list[SourceSymbol] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
