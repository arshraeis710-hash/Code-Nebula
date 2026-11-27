
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Iterable
from urllib.parse import unquote, urlparse

import networkx as nx

from .parser import ParsedModule
from .source_models import (
    DependencyReference,
    FileAnalysis,
    SourceFile,
    SourceSymbol,
)


# =========================================================
# GRAPH CONFIGURATION
# =========================================================

_EXACT_BETWEENNESS_LIMIT = 500
_BETWEENNESS_SAMPLE_SIZE = 100

_RESOURCE_KINDS = {
    "resource_reference",
    "html_resource",
    "image",
    "font",
}

_EXTERNAL_SCHEMES = {
    "http",
    "https",
    "data",
    "mailto",
    "tel",
    "javascript",
}

_RESOLUTION_EXTENSIONS = (
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".css",
    ".html",
    ".htm",
    ".py",
)

_INDEX_FILENAMES = (
    "index.js",
    "index.jsx",
    "index.mjs",
    "index.cjs",
    "index.html",
)


# =========================================================
# GRAPH DATA STRUCTURES
# =========================================================

@dataclass(frozen=True, slots=True)
class DependencyNode:
    """Analytical information associated with a project source file."""

    module_name: str
    path: str
    label: str

    fan_in: int
    fan_out: int

    in_degree_centrality: float
    out_degree_centrality: float
    betweenness_centrality: float

    class_count: int
    function_count: int

    is_in_cycle: bool
    self_dependency: bool

    language: str = "python"
    symbol_count: int = 0
    complexity: float | None = None


@dataclass(frozen=True, slots=True)
class DependencyEdge:
    """A directed code dependency between two project files."""

    source: str
    target: str

    import_count: int
    imported_names: tuple[str, ...]
    import_kinds: tuple[str, ...]

    relative_import_count: int

    dependency_types: tuple[str, ...] = ()
    line_numbers: tuple[int, ...] = ()
    is_code_dependency: bool = True


@dataclass(frozen=True, slots=True)
class ResourceEdge:
    """A visual reference to a non-code resource."""

    source: str
    target: str
    reference_type: str
    line: int | None = None


@dataclass(frozen=True, slots=True)
class GraphAnalysis:
    """Complete unified dependency graph analysis."""

    # Code dependencies only. Resource references are separate.
    graph: nx.DiGraph = field(repr=False, compare=False)

    nodes: tuple[DependencyNode, ...]
    edges: tuple[DependencyEdge, ...]

    circular_components: tuple[tuple[str, ...], ...]

    total_modules: int
    total_dependencies: int
    weakly_connected_components: int

    resource_edges: tuple[ResourceEdge, ...] = ()

    @property
    def cyclic_module_count(self) -> int:
        return len({
            module
            for component in self.circular_components
            for module in component
        })


# =========================================================
# LEGACY PYTHON INPUT COMPATIBILITY
# =========================================================

def _convert_parsed_module(
    parsed: ParsedModule,
) -> FileAnalysis:
    """
    Convert the original Python parser result into the
    unified FileAnalysis representation.

    This preserves compatibility with existing graph and
    impact tests that call build_dependency_graph() directly
    using ParsedModule instances.
    """

    relative_path = parsed.path.replace("\\", "/")

    dependencies = []

    for reference in parsed.imports:

        if reference.kind == "import":
            target = reference.module

        else:
            target = (
                "." * reference.level
            ) + reference.module

            if not target:
                target = "." * reference.level

        dependencies.append(
            DependencyReference(
                target=target,
                kind=f"python_{reference.kind}",
                is_code_dependency=True,
            )
        )

    symbols = []

    for function in parsed.functions:
        symbols.append(
            SourceSymbol(
                name=function.name,
                kind="function",
                qualified_name=function.qualified_name,
                line=function.line,
                end_line=function.end_line,
                complexity=None,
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

    imports = [
        {
            "module": reference.module,
            "names": list(reference.names),
            "aliases": list(reference.aliases),
            "level": reference.level,
            "kind": reference.kind,
        }
        for reference in parsed.imports
    ]

    return FileAnalysis(
        source=SourceFile(
            path=Path(relative_path),
            relative_path=relative_path,
            language="python",
            source_code=parsed.source_code,
        ),
        dependencies=dependencies,
        symbols=symbols,
        metrics={},
        issues=[],
        metadata={
            "module_name": parsed.module_name,
            "imports": imports,
        },
    )


def _normalize_analyses(
    analyses: Iterable[FileAnalysis | ParsedModule],
) -> list[FileAnalysis]:
    """Normalize legacy and unified analysis inputs."""

    normalized = []

    for analysis in analyses:

        if isinstance(analysis, FileAnalysis):
            normalized.append(analysis)

        elif isinstance(analysis, ParsedModule):
            normalized.append(
                _convert_parsed_module(analysis)
            )

        else:
            raise TypeError(
                "build_dependency_graph() accepts only "
                "FileAnalysis or ParsedModule instances. "
                f"Received: {type(analysis).__name__}"
            )

    return normalized


# =========================================================
# SOURCE IDENTIFICATION
# =========================================================

def _python_module_name(analysis: FileAnalysis) -> str:
    """Preserve the existing dotted Python module identifiers."""

    module_name = analysis.metadata.get("module_name")

    if module_name:
        return str(module_name)

    path = PurePosixPath(
        analysis.source.relative_path.replace("\\", "/")
    )

    parts = list(path.with_suffix("").parts)

    if parts and parts[-1] == "__init__":
        parts.pop()

    return ".".join(parts)


def _file_identifier(analysis: FileAnalysis) -> str:
    """Return a stable, language-aware source-file identifier."""

    language = analysis.source.language.casefold()

    if language == "python":
        return _python_module_name(analysis)

    relative_path = (
        analysis.source.relative_path.replace("\\", "/")
    )

    return f"{language}:{relative_path}"


# =========================================================
# REFERENCE CLASSIFICATION
# =========================================================

def _is_external_reference(target: str) -> bool:
    """Determine whether a reference points outside the project."""

    target = target.strip()

    if not target or target.startswith(("#", "//")):
        return True

    parsed = urlparse(target)

    if parsed.scheme.casefold() in _EXTERNAL_SCHEMES:
        return True

    if parsed.scheme:
        return True

    return bool(parsed.netloc)


def _is_code_dependency(
    reference: DependencyReference,
) -> bool:
    """Keep resource references out of the code dependency graph."""

    if not reference.is_code_dependency:
        return False

    if reference.kind.casefold() in _RESOURCE_KINDS:
        return False

    return True


def _clean_reference(target: str) -> str:
    """Remove URL query strings and fragments from local references."""

    target = target.strip().replace("\\", "/")

    parsed = urlparse(target)

    return unquote(parsed.path)


# =========================================================
# LOCAL FILE RESOLUTION
# =========================================================

def _normalize_relative_path(path: str) -> str | None:
    """Normalize a project-relative POSIX path safely."""

    import posixpath

    normalized = posixpath.normpath(path)

    if normalized in ("", "."):
        return None

    if normalized == ".." or normalized.startswith("../"):
        return None

    if normalized.startswith("/"):
        return None

    return normalized


def _resolve_local_path(
    source_path: str,
    target: str,
    known_paths: set[str],
    allow_bare: bool = False,
) -> str | None:
    """Resolve a local file reference against discovered project files."""

    import posixpath

    target = target.strip().replace("\\", "/")

    if not target or _is_external_reference(target):
        return None

    cleaned = _clean_reference(target)

    if not cleaned:
        return None

    if cleaned.startswith("/"):
        candidate = cleaned.lstrip("/")

    elif (
        cleaned.startswith("./")
        or cleaned.startswith("../")
        or allow_bare
    ):
        source_directory = posixpath.dirname(source_path)

        candidate = posixpath.join(
            source_directory,
            cleaned,
        )

    else:
        # Bare JavaScript package imports are external unless
        # configuration-aware resolution is implemented.
        return None

    normalized = _normalize_relative_path(candidate)

    if normalized is None:
        return None

    if normalized in known_paths:
        return normalized

    if not PurePosixPath(normalized).suffix:

        for extension in _RESOLUTION_EXTENSIONS:
            extended = normalized + extension

            if extended in known_paths:
                return extended

    for index_name in _INDEX_FILENAMES:
        indexed = posixpath.join(
            normalized,
            index_name,
        )

        if indexed in known_paths:
            return indexed

    return None


def _resolve_absolute_reference(
    resolved_path: Path,
    source_path: str,
    analyses_by_absolute_path: dict[Path, FileAnalysis],
    analyses_by_path: dict[str, FileAnalysis],
    known_paths: set[str],
) -> FileAnalysis | None:
    """Resolve adapter-provided absolute or relative paths."""

    candidate = Path(resolved_path).expanduser()

    if candidate.is_absolute():
        try:
            return analyses_by_absolute_path.get(
                candidate.resolve()
            )
        except (OSError, RuntimeError):
            return None

    resolved_relative = _resolve_local_path(
        source_path,
        candidate.as_posix(),
        known_paths,
        allow_bare=True,
    )

    if resolved_relative is None:
        return None

    return analyses_by_path.get(resolved_relative)


# =========================================================
# PYTHON IMPORT RESOLUTION
# =========================================================

def _resolve_python_import_reference(
    analysis: FileAnalysis,
    reference: dict,
    known_python_modules: set[str],
) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """
    Resolve one Python import metadata entry.

    Each resolved target is associated only with the names
    from its corresponding import statement.
    """

    current_module = _python_module_name(analysis)

    source_path = PurePosixPath(
        analysis.source.relative_path.replace("\\", "/")
    )

    parts = current_module.split(".") if current_module else []

    is_package_initializer = source_path.name == "__init__.py"

    package_parts = (
        parts
        if is_package_initializer
        else parts[:-1]
    )

    module = str(reference.get("module", "") or "")

    try:
        level = max(0, int(reference.get("level", 0)))
    except (TypeError, ValueError):
        level = 0

    kind = str(reference.get("kind", "import"))

    raw_names = reference.get("names", [])

    names = tuple(
        str(name)
        for name in raw_names
        if isinstance(name, str) and name
    ) if isinstance(raw_names, (list, tuple)) else ()

    if level == 0:
        base = module

    else:
        ascend = level - 1

        if not package_parts or ascend >= len(package_parts):
            return ()

        resolved_parts = package_parts[
            :len(package_parts) - ascend
        ]

        if module:
            resolved_parts.extend(module.split("."))

        base = ".".join(resolved_parts)

    resolved_targets: dict[str, set[str]] = {}

    def add_target(
        target: str,
        imported_names: tuple[str, ...],
    ) -> None:
        if target not in known_python_modules:
            return

        resolved_targets.setdefault(
            target,
            set(),
        ).update(imported_names)

    if kind == "import":
        add_target(base, names)

    else:
        add_target(base, names)

        for imported_name in names:

            if imported_name == "*":
                continue

            candidate = (
                f"{base}.{imported_name}"
                if base
                else imported_name
            )

            add_target(
                candidate,
                (imported_name,),
            )

    return tuple(
        (
            target,
            tuple(sorted(imported_names)),
        )
        for target, imported_names in sorted(
            resolved_targets.items()
        )
    )


def _resolve_python_targets(
    analysis: FileAnalysis,
    known_python_modules: set[str],
) -> tuple[str, ...]:
    """Return all resolved Python targets for a file."""

    references = analysis.metadata.get("imports", [])

    if not isinstance(references, (list, tuple)):
        return ()

    targets = set()

    for reference in references:

        if not isinstance(reference, dict):
            continue

        resolved = _resolve_python_import_reference(
            analysis,
            reference,
            known_python_modules,
        )

        targets.update(
            target
            for target, _ in resolved
        )

    return tuple(sorted(targets))


# =========================================================
# GRAPH EDGE HELPERS
# =========================================================

def _ensure_graph_edge(
    graph: nx.DiGraph,
    source: str,
    target: str,
) -> dict:
    """Create an aggregated edge if necessary and return its data."""

    if not graph.has_edge(source, target):
        graph.add_edge(
            source,
            target,
            import_count=0,
            imported_names=set(),
            import_kinds=set(),
            dependency_types=set(),
            line_numbers=set(),
            relative_import_count=0,
        )

    return graph[source][target]


def _add_code_dependency(
    graph: nx.DiGraph,
    source: str,
    target: str,
    kind: str,
    imported_names: tuple[str, ...] = (),
    line: int | None = None,
    is_relative: bool = False,
) -> None:
    """Add one resolved code dependency to the analytical graph."""

    edge = _ensure_graph_edge(
        graph,
        source,
        target,
    )

    edge["import_count"] += 1

    # Preserve the original Python import-kind representation.
    # Keep language-prefixed relationship types separately.
    import_kind = (
        kind.removeprefix("python_")
        if kind.startswith("python_")
        else kind
    )

    edge["import_kinds"].add(import_kind)
    edge["dependency_types"].add(kind)

    edge["imported_names"].update(imported_names)

    if line is not None:
        edge["line_numbers"].add(line)

    if is_relative:
        edge["relative_import_count"] += 1


# =========================================================
# CIRCULAR DEPENDENCIES
# =========================================================

def _find_circular_components(
    graph: nx.DiGraph,
) -> tuple[tuple[str, ...], ...]:
    """Find strongly connected groups, including self-dependencies."""

    components = []

    for component in nx.strongly_connected_components(graph):

        if len(component) > 1:
            components.append(tuple(sorted(component)))
            continue

        module = next(iter(component))

        if graph.has_edge(module, module):
            components.append((module,))

    return tuple(sorted(components))


# =========================================================
# CENTRALITY
# =========================================================

def _calculate_betweenness(
    graph: nx.DiGraph,
) -> dict[str, float]:
    """Use exact or deterministic sampled betweenness centrality."""

    node_count = graph.number_of_nodes()

    if node_count == 0:
        return {}

    if node_count <= _EXACT_BETWEENNESS_LIMIT:
        return nx.betweenness_centrality(
            graph,
            normalized=True,
        )

    return nx.betweenness_centrality(
        graph,
        k=min(_BETWEENNESS_SAMPLE_SIZE, node_count),
        normalized=True,
        seed=42,
    )


# =========================================================
# UNIFIED DEPENDENCY GRAPH
# =========================================================

def build_dependency_graph(
    analyses: Iterable[FileAnalysis | ParsedModule],
) -> GraphAnalysis:
    """
    Build a unified project graph from language-adapter results.

    Supports both:
        - FileAnalysis from the new language adapters.
        - ParsedModule from the original Python parser.

    Python identifiers remain dotted module names.

    Other languages use identifiers such as:
        javascript:src/main.js
        css:styles/site.css
        html:index.html

    Graph direction:
        importer -> imported module

    The analytical graph contains code dependencies only.
    Resource references are returned separately.
    """

    # -----------------------------------------------------
    # 1. NORMALIZE AND SORT ANALYSIS INPUT
    # -----------------------------------------------------

    analysis_list = _normalize_analyses(analyses)

    analysis_list.sort(
        key=lambda item: (
            item.source.language.casefold(),
            item.source.relative_path.replace("\\", "/"),
        )
    )

    analyses_by_id: dict[str, FileAnalysis] = {}
    analyses_by_path: dict[str, FileAnalysis] = {}
    analyses_by_absolute_path: dict[Path, FileAnalysis] = {}

    for analysis in analysis_list:

        identifier = _file_identifier(analysis)

        relative_path = (
            analysis.source.relative_path.replace("\\", "/")
        )

        if identifier in analyses_by_id:
            if analysis.source.language.casefold() == "python":
                raise ValueError(
                    f"Duplicate module identifier detected: {identifier}"
                )

            raise ValueError(
                f"Duplicate source identifier detected: {identifier}"
            )

        if relative_path in analyses_by_path:
            raise ValueError(
                f"Duplicate source path detected: {relative_path}"
            )

        analyses_by_id[identifier] = analysis
        analyses_by_path[relative_path] = analysis

        try:
            absolute_path = analysis.source.path.resolve()
            analyses_by_absolute_path[absolute_path] = analysis
        except (OSError, RuntimeError):
            pass

    known_python_modules = {
        identifier
        for identifier, analysis in analyses_by_id.items()
        if analysis.source.language.casefold() == "python"
    }

    known_paths = set(analyses_by_path)

    graph = nx.DiGraph()

    resource_edges: list[ResourceEdge] = []

    # -----------------------------------------------------
    # 2. ADD ALL SOURCE NODES
    # -----------------------------------------------------

    for identifier, analysis in analyses_by_id.items():

        symbols = analysis.symbols

        functions = sum(
            1
            for symbol in symbols
            if symbol.kind == "function"
        )

        classes = sum(
            1
            for symbol in symbols
            if symbol.kind == "class"
        )

        complexity_values = [
            symbol.complexity
            for symbol in symbols
            if (
                symbol.kind == "function"
                and isinstance(symbol.complexity, (int, float))
                and not isinstance(symbol.complexity, bool)
            )
        ]

        average_complexity = (
            sum(complexity_values) / len(complexity_values)
            if complexity_values
            else None
        )

        relative_path = (
            analysis.source.relative_path.replace("\\", "/")
        )

        graph.add_node(
            identifier,
            module_name=identifier,
            path=relative_path,
            label=PurePosixPath(relative_path).name,
            language=analysis.source.language,
            class_count=classes,
            function_count=functions,
            symbol_count=len(symbols),
            complexity=average_complexity,
        )

    # -----------------------------------------------------
    # 3. BUILD CODE DEPENDENCY EDGES
    # -----------------------------------------------------

    for identifier, analysis in analyses_by_id.items():

        language = analysis.source.language.casefold()

        source_path = (
            analysis.source.relative_path.replace("\\", "/")
        )

        # -------------------------------------------------
        # PYTHON IMPORTS
        # -------------------------------------------------

        if language == "python":

            references = analysis.metadata.get("imports", [])

            if not isinstance(references, (list, tuple)):
                references = []

            for reference in references:

                if not isinstance(reference, dict):
                    continue

                resolved_targets = _resolve_python_import_reference(
                    analysis,
                    reference,
                    known_python_modules,
                )

                kind = str(
                    reference.get("kind", "import")
                )

                try:
                    level = int(reference.get("level", 0))
                except (TypeError, ValueError):
                    level = 0

                raw_line = reference.get("line")

                line = (
                    raw_line
                    if isinstance(raw_line, int)
                    and not isinstance(raw_line, bool)
                    else None
                )

                for target, imported_names in resolved_targets:

                    _add_code_dependency(
                        graph=graph,
                        source=identifier,
                        target=target,
                        kind=f"python_{kind}",
                        imported_names=imported_names,
                        line=line,
                        is_relative=level > 0,
                    )

            continue

        # -------------------------------------------------
        # JAVASCRIPT, CSS AND HTML REFERENCES
        # -------------------------------------------------

        for reference in analysis.dependencies:

            if not _is_code_dependency(reference):

                if not _is_external_reference(reference.target):

                    resource_target = _clean_reference(
                        reference.target
                    )

                    if resource_target:
                        resource_edges.append(
                            ResourceEdge(
                                source=identifier,
                                target=resource_target,
                                reference_type=reference.kind,
                                line=reference.line,
                            )
                        )

                continue

            # Adapter-provided resolved path.
            target_analysis = None

            if reference.resolved_path is not None:
                target_analysis = _resolve_absolute_reference(
                    reference.resolved_path,
                    source_path,
                    analyses_by_absolute_path,
                    analyses_by_path,
                    known_paths,
                )

            # Resolve a local project file if no adapter-provided
            # target has been found.
            if target_analysis is None:

                allow_bare = reference.kind in {
                    "html_script",
                    "html_stylesheet",
                    "css_import",
                }

                resolved_path = _resolve_local_path(
                    source_path,
                    reference.target,
                    known_paths,
                    allow_bare=allow_bare,
                )

                if resolved_path is not None:
                    target_analysis = analyses_by_path.get(
                        resolved_path
                    )

            # Unresolved external packages and non-project files
            # do not create internal dependency edges.
            if target_analysis is None:
                continue

            target_id = _file_identifier(target_analysis)

            is_relative = (
                reference.target.startswith("./")
                or reference.target.startswith("../")
            )

            _add_code_dependency(
                graph=graph,
                source=identifier,
                target=target_id,
                kind=reference.kind,
                line=reference.line,
                is_relative=is_relative,
            )

    # -----------------------------------------------------
    # 4. NORMALIZE EDGE ATTRIBUTE COLLECTIONS
    # -----------------------------------------------------

    for _, _, data in graph.edges(data=True):

        for key in (
            "imported_names",
            "import_kinds",
            "dependency_types",
            "line_numbers",
        ):
            data[key] = tuple(sorted(data[key]))

    # -----------------------------------------------------
    # 5. CIRCULAR DEPENDENCY ANALYSIS
    # -----------------------------------------------------

    circular_components = _find_circular_components(graph)

    cyclic_modules = {
        module
        for component in circular_components
        for module in component
    }

    # -----------------------------------------------------
    # 6. CENTRALITY ANALYSIS
    # -----------------------------------------------------

    betweenness = _calculate_betweenness(graph)

    node_count = graph.number_of_nodes()
    denominator = node_count - 1

    # -----------------------------------------------------
    # 7. BUILD SERIALIZED NODE RECORDS
    # -----------------------------------------------------

    nodes = []

    for identifier in sorted(graph.nodes):

        data = graph.nodes[identifier]

        fan_in = sum(
            1
            for predecessor in graph.predecessors(identifier)
            if predecessor != identifier
        )

        fan_out = sum(
            1
            for successor in graph.successors(identifier)
            if successor != identifier
        )

        complexity = data["complexity"]

        nodes.append(
            DependencyNode(
                module_name=identifier,
                path=data["path"],
                label=data["label"],

                fan_in=fan_in,
                fan_out=fan_out,

                in_degree_centrality=round(
                    fan_in / denominator
                    if denominator > 0
                    else 0.0,
                    6,
                ),

                out_degree_centrality=round(
                    fan_out / denominator
                    if denominator > 0
                    else 0.0,
                    6,
                ),

                betweenness_centrality=round(
                    betweenness.get(identifier, 0.0),
                    6,
                ),

                class_count=data["class_count"],
                function_count=data["function_count"],

                is_in_cycle=identifier in cyclic_modules,

                self_dependency=graph.has_edge(
                    identifier,
                    identifier,
                ),

                language=data["language"],
                symbol_count=data["symbol_count"],

                complexity=(
                    round(complexity, 2)
                    if complexity is not None
                    else None
                ),
            )
        )

    # -----------------------------------------------------
    # 8. BUILD SERIALIZED EDGE RECORDS
    # -----------------------------------------------------

    edges = []

    for source, target, data in sorted(
        graph.edges(data=True)
    ):

        edges.append(
            DependencyEdge(
                source=source,
                target=target,

                import_count=data["import_count"],

                imported_names=data["imported_names"],

                import_kinds=data["import_kinds"],

                relative_import_count=(
                    data["relative_import_count"]
                ),

                dependency_types=data["dependency_types"],

                line_numbers=data["line_numbers"],

                is_code_dependency=True,
            )
        )

    # -----------------------------------------------------
    # 9. CONNECTED COMPONENT ANALYSIS
    # -----------------------------------------------------

    weak_components = (
        nx.number_weakly_connected_components(graph)
        if node_count
        else 0
    )

    # -----------------------------------------------------
    # 10. RETURN COMPLETE GRAPH ANALYSIS
    # -----------------------------------------------------

    return GraphAnalysis(
        graph=graph,
        nodes=tuple(nodes),
        edges=tuple(edges),
        circular_components=circular_components,
        total_modules=node_count,
        total_dependencies=graph.number_of_edges(),
        weakly_connected_components=weak_components,
        resource_edges=tuple(resource_edges),
    )
