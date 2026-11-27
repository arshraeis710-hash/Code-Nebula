
from __future__ import annotations

import ast
import io
import tokenize

from dataclasses import dataclass

from .parser import FunctionInfo, ParsedModule


# =========================================================
# DATA STRUCTURES
# =========================================================

@dataclass(frozen=True, slots=True)
class FunctionMetric:
    """Metrics associated with an individual function."""

    name: str
    qualified_name: str
    line: int
    end_line: int | None
    argument_count: int
    cyclomatic_complexity: int

    is_async: bool
    is_method: bool
    is_nested: bool


@dataclass(frozen=True, slots=True)
class ModuleMetrics:
    """Aggregated structural metrics for a Python module."""

    path: str
    module_name: str

    total_lines: int
    code_lines: int
    comment_lines: int
    blank_lines: int

    import_statements: int
    imported_names: int

    class_count: int
    function_count: int

    module_complexity: int
    total_function_complexity: int
    average_function_complexity: float
    max_function_complexity: int

    function_metrics: tuple[FunctionMetric, ...]


# =========================================================
# SOURCE LINE ANALYSIS
# =========================================================

def _count_source_lines(source_code: str) -> tuple[int, int, int, int]:
    """
    Count physical, code, comment-only and blank lines.

    Tokenization distinguishes actual comments from lines
    containing strings that happen to begin with '#'.
    """

    total_lines = len(source_code.splitlines())

    code_line_numbers = set()
    comment_line_numbers = set()

    ignored_tokens = {
        tokenize.NL,
        tokenize.NEWLINE,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.ENDMARKER,
        tokenize.ENCODING,
    }

    tokens = tokenize.generate_tokens(
        io.StringIO(source_code).readline
    )

    for token in tokens:

        if token.type == tokenize.COMMENT:
            comment_line_numbers.add(token.start[0])

        elif token.type not in ignored_tokens:

            start_line = token.start[0]
            end_line = token.end[0]

            code_line_numbers.update(
                range(start_line, end_line + 1)
            )

    code_lines = len(code_line_numbers)

    # Inline comments are counted as code lines, not
    # comment-only lines.
    comment_lines = len(
        comment_line_numbers - code_line_numbers
    )

    blank_lines = max(
        0,
        total_lines - code_lines - comment_lines
    )

    return (
        total_lines,
        code_lines,
        comment_lines,
        blank_lines,
    )


# =========================================================
# FUNCTION NODE COLLECTION
# =========================================================

class _FunctionNodeCollector(ast.NodeVisitor):
    """Map parsed function definitions back to their AST nodes."""

    def __init__(self):
        self.scope_names: list[str] = []

        self.nodes: dict[
            tuple[str, int],
            ast.FunctionDef | ast.AsyncFunctionDef
        ] = {}

    def visit_ClassDef(self, node: ast.ClassDef) -> None:

        self.scope_names.append(node.name)

        self.generic_visit(node)

        self.scope_names.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:

        self._collect_function(node)

    def visit_AsyncFunctionDef(
        self,
        node: ast.AsyncFunctionDef,
    ) -> None:

        self._collect_function(node)

    def _collect_function(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
    ) -> None:

        qualified_name = ".".join(
            self.scope_names + [node.name]
        )

        self.nodes[
            (qualified_name, node.lineno)
        ] = node

        self.scope_names.append(node.name)

        self.generic_visit(node)

        self.scope_names.pop()


# =========================================================
# CYCLOMATIC COMPLEXITY
# =========================================================

class _ComplexityVisitor(ast.NodeVisitor):
    """
    Estimate cyclomatic complexity.

    Base complexity: 1

    Additional decision points:
    - if / elif
    - for / async for
    - while
    - ternary expressions
    - and / or conditions
    - exception handlers
    - comprehension loops and filters
    - match cases
    """

    def __init__(self, include_class_bodies: bool = False):

        self.complexity = 1
        self.include_class_bodies = include_class_bodies

    def visit_If(self, node: ast.If) -> None:

        self.complexity += 1
        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:

        self.complexity += 1
        self.generic_visit(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:

        self.complexity += 1
        self.generic_visit(node)

    def visit_While(self, node: ast.While) -> None:

        self.complexity += 1
        self.generic_visit(node)

    def visit_IfExp(self, node: ast.IfExp) -> None:

        self.complexity += 1
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:

        self.complexity += max(
            0,
            len(node.values) - 1
        )

        self.generic_visit(node)

    def visit_ExceptHandler(
        self,
        node: ast.ExceptHandler,
    ) -> None:

        self.complexity += 1
        self.generic_visit(node)

    def visit_comprehension(self, node: ast.comprehension) -> None:

        # Each comprehension generator adds a loop.
        self.complexity += 1

        # Each filter adds another decision point.
        self.complexity += len(node.ifs)

        self.generic_visit(node)

    def visit_Match(self, node: ast.Match) -> None:

        # The first case establishes the initial branch.
        self.complexity += max(
            0,
            len(node.cases) - 1
        )

        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        # Nested function bodies are measured separately.
        return

    def visit_AsyncFunctionDef(
        self,
        node: ast.AsyncFunctionDef,
    ) -> None:
        return

    def visit_Lambda(self, node: ast.Lambda) -> None:
        # Lambda bodies are not included in their enclosing
        # function's complexity.
        return

    def visit_ClassDef(self, node: ast.ClassDef) -> None:

        if self.include_class_bodies:
            self.generic_visit(node)

        # Otherwise, exclude nested class bodies.


def _calculate_complexity(
    statements: list[ast.stmt],
    include_class_bodies: bool = False,
) -> int:
    """Calculate estimated complexity for a block of statements."""

    visitor = _ComplexityVisitor(
        include_class_bodies=include_class_bodies
    )

    for statement in statements:
        visitor.visit(statement)

    return visitor.complexity


# =========================================================
# MAIN METRICS FUNCTION
# =========================================================

def calculate_module_metrics(
    parsed_module: ParsedModule,
) -> ModuleMetrics:
    """
    Calculate source and structural metrics for a parsed module.

    Does not access the filesystem or reparse source code.
    """

    (
        total_lines,
        code_lines,
        comment_lines,
        blank_lines,
    ) = _count_source_lines(
        parsed_module.source_code
    )

    # Match function metadata with actual AST nodes.
    collector = _FunctionNodeCollector()
    collector.visit(parsed_module.tree)

    function_metrics = []

    for function in parsed_module.functions:

        function_node = collector.nodes.get(
            (function.qualified_name, function.line)
        )

        if function_node is None:
            raise ValueError(
                "Could not find AST node for function: "
                f"{function.qualified_name}"
            )

        complexity = _calculate_complexity(
            function_node.body
        )

        function_metrics.append(
            FunctionMetric(
                name=function.name,
                qualified_name=function.qualified_name,
                line=function.line,
                end_line=function.end_line,
                argument_count=function.argument_count,
                cyclomatic_complexity=complexity,
                is_async=function.is_async,
                is_method=function.is_method,
                is_nested=function.is_nested,
            )
        )

    complexities = [
        metric.cyclomatic_complexity
        for metric in function_metrics
    ]

    function_count = len(function_metrics)

    total_function_complexity = sum(complexities)

    average_function_complexity = (
        round(
            total_function_complexity / function_count,
            2
        )
        if function_count
        else 0.0
    )

    max_function_complexity = (
        max(complexities)
        if complexities
        else 0
    )

    # Module-level complexity excludes function bodies.
    # Class-level executable statements are included.
    module_complexity = _calculate_complexity(
        parsed_module.tree.body,
        include_class_bodies=True,
    )

    return ModuleMetrics(
        path=parsed_module.path,
        module_name=parsed_module.module_name,

        total_lines=total_lines,
        code_lines=code_lines,
        comment_lines=comment_lines,
        blank_lines=blank_lines,

        import_statements=len(parsed_module.imports),
        imported_names=sum(
            len(reference.names)
            for reference in parsed_module.imports
        ),

        class_count=len(parsed_module.classes),
        function_count=function_count,

        module_complexity=module_complexity,
        total_function_complexity=total_function_complexity,
        average_function_complexity=average_function_complexity,
        max_function_complexity=max_function_complexity,

        function_metrics=tuple(function_metrics),
    )
