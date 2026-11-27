
from __future__ import annotations

import ast
import tokenize

from dataclasses import dataclass, field
from pathlib import Path


# =========================================================
# DATA STRUCTURES
# =========================================================

@dataclass(frozen=True, slots=True)
class ImportReference:
    """Represents one import statement or imported module."""

    module: str
    names: tuple[str, ...]
    aliases: tuple[str | None, ...]
    level: int
    kind: str


@dataclass(frozen=True, slots=True)
class FunctionInfo:
    """Information extracted from a function or method."""

    name: str
    qualified_name: str
    line: int
    end_line: int | None
    argument_count: int
    is_async: bool
    is_method: bool
    is_nested: bool
    decorators: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ClassInfo:
    """Information extracted from a class."""

    name: str
    qualified_name: str
    line: int
    end_line: int | None
    bases: tuple[str, ...]
    decorators: tuple[str, ...]


@dataclass(slots=True)
class ParsedModule:
    """Complete analysis result for one Python module."""

    path: str
    module_name: str

    imports: list[ImportReference]
    functions: list[FunctionInfo]
    classes: list[ClassInfo]

    # Retain source text for downstream metrics analysis.
    source_code: str = field(repr=False, compare=False)

    # Retain the original AST to avoid parsing the file again.
    tree: ast.Module = field(repr=False, compare=False)


# =========================================================
# AST EXPRESSION HELPERS
# =========================================================

def _expression_name(node: ast.expr) -> str:
    """Convert a common AST expression into readable text."""

    if isinstance(node, ast.Name):
        return node.id

    if isinstance(node, ast.Attribute):
        return f"{_expression_name(node.value)}.{node.attr}"

    if isinstance(node, ast.Call):
        return _expression_name(node.func)

    if isinstance(node, ast.Subscript):
        return _expression_name(node.value)

    return ast.unparse(node)


def _get_decorators(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
) -> tuple[str, ...]:
    """Extract readable decorator names."""

    return tuple(
        _expression_name(
            decorator.func if isinstance(decorator, ast.Call) else decorator
        )
        for decorator in node.decorator_list
    )


# =========================================================
# AST DEFINITION COLLECTOR
# =========================================================

class _DefinitionCollector(ast.NodeVisitor):
    """Collect classes and functions while tracking their scope."""

    def __init__(self):
        self.functions: list[FunctionInfo] = []
        self.classes: list[ClassInfo] = []

        self.scope_names: list[str] = []
        self.scope_kinds: list[str] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:

        qualified_name = ".".join(
            self.scope_names + [node.name]
        )

        self.classes.append(
            ClassInfo(
                name=node.name,
                qualified_name=qualified_name,
                line=node.lineno,
                end_line=node.end_lineno,
                bases=tuple(
                    _expression_name(base)
                    for base in node.bases
                ),
                decorators=_get_decorators(node),
            )
        )

        self.scope_names.append(node.name)
        self.scope_kinds.append("class")

        self.generic_visit(node)

        self.scope_names.pop()
        self.scope_kinds.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._collect_function(node, is_async=False)

    def visit_AsyncFunctionDef(
        self,
        node: ast.AsyncFunctionDef,
    ) -> None:
        self._collect_function(node, is_async=True)

    def _collect_function(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        is_async: bool,
    ) -> None:

        qualified_name = ".".join(
            self.scope_names + [node.name]
        )

        parent_kind = (
            self.scope_kinds[-1]
            if self.scope_kinds
            else None
        )

        arguments = node.args

        argument_count = (
            len(arguments.posonlyargs)
            + len(arguments.args)
            + len(arguments.kwonlyargs)
            + int(arguments.vararg is not None)
            + int(arguments.kwarg is not None)
        )

        self.functions.append(
            FunctionInfo(
                name=node.name,
                qualified_name=qualified_name,
                line=node.lineno,
                end_line=node.end_lineno,
                argument_count=argument_count,
                is_async=is_async,
                is_method=parent_kind == "class",
                is_nested=parent_kind == "function",
                decorators=_get_decorators(node),
            )
        )

        self.scope_names.append(node.name)
        self.scope_kinds.append("function")

        self.generic_visit(node)

        self.scope_names.pop()
        self.scope_kinds.pop()


# =========================================================
# IMPORT COLLECTOR
# =========================================================

class _ImportCollector(ast.NodeVisitor):
    """Collect normal and relative Python imports."""

    def __init__(self):
        self.imports: list[ImportReference] = []

    def visit_Import(self, node: ast.Import) -> None:

        for alias in node.names:
            self.imports.append(
                ImportReference(
                    module=alias.name,
                    names=(alias.name,),
                    aliases=(alias.asname,),
                    level=0,
                    kind="import",
                )
            )

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:

        self.imports.append(
            ImportReference(
                module=node.module or "",
                names=tuple(
                    alias.name for alias in node.names
                ),
                aliases=tuple(
                    alias.asname for alias in node.names
                ),
                level=node.level,
                kind="from",
            )
        )


# =========================================================
# MODULE NAME RESOLUTION
# =========================================================

def _get_module_name(
    file_path: Path,
    project_root: Path,
) -> str:
    """Convert a Python file path into its dotted module name."""

    relative_path = file_path.relative_to(project_root)

    parts = list(
        relative_path.with_suffix("").parts
    )

    # A package initializer represents the package itself.
    if parts and parts[-1] == "__init__":
        parts.pop()

    return ".".join(parts) or project_root.name


# =========================================================
# MAIN PARSER FUNCTION
# =========================================================

def parse_python_file(
    file_path: str | Path,
    project_root: str | Path,
) -> ParsedModule:
    """
    Parse one Python file and extract structural information.

    Extracts:
    - Imports and aliases
    - Classes and inheritance
    - Functions and methods
    - Nested functions
    - Async functions
    - Decorators
    - Function arguments
    - Source locations

    Retains both the source code and original AST for
    downstream metrics and graph analysis.

    SyntaxError and file-reading errors are propagated.
    """

    source_path = Path(file_path).expanduser().resolve()
    root_path = Path(project_root).expanduser().resolve()

    if not root_path.is_dir():
        raise NotADirectoryError(
            f"Project root is not a directory: {root_path}"
        )

    if not source_path.is_file():
        raise FileNotFoundError(
            f"Python file does not exist: {source_path}"
        )

    if source_path.suffix.casefold() != ".py":
        raise ValueError(
            f"Expected a Python file, received: {source_path.name}"
        )

    try:
        relative_path = source_path.relative_to(root_path)

    except ValueError as error:
        raise ValueError(
            "Python file must be inside the project directory."
        ) from error

    # Respect Python source encoding declarations.
    with tokenize.open(source_path) as source_file:
        source_code = source_file.read()

    # Parse the source exactly once.
    tree = ast.parse(
        source_code,
        filename=str(source_path),
        type_comments=True,
    )

    # Collect classes and functions.
    definition_collector = _DefinitionCollector()
    definition_collector.visit(tree)

    # Collect imports.
    import_collector = _ImportCollector()
    import_collector.visit(tree)

    return ParsedModule(
        path=relative_path.as_posix(),
        module_name=_get_module_name(
            source_path,
            root_path,
        ),
        imports=import_collector.imports,
        functions=definition_collector.functions,
        classes=definition_collector.classes,
        source_code=source_code,
        tree=tree,
    )
