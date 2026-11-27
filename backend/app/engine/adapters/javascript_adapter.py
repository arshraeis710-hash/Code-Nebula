
from pathlib import Path

from tree_sitter_language_pack import get_parser

from backend.app.engine.adapters.base import BaseLanguageAdapter
from backend.app.engine.source_models import (
    DependencyReference,
    FileAnalysis,
    SourceFile,
    SourceSymbol,
)


class JavaScriptAdapter(BaseLanguageAdapter):
    """Analyzes JavaScript and converts results into the shared format."""

    FUNCTION_TYPES = {
        "function_declaration",
        "function_expression",
        "arrow_function",
        "method_definition",
        "generator_function_declaration",
        "generator_function",
    }

    CLASS_TYPES = {
        "class_declaration",
        "class",
    }

    BRANCH_TYPES = {
        "if_statement",
        "for_statement",
        "for_in_statement",
        "while_statement",
        "do_statement",
        "switch_case",
        "catch_clause",
        "ternary_expression",
    }

    LOGICAL_OPERATORS = {
        "&&",
        "||",
        "??",
    }

    def __init__(self, project_root: str | Path) -> None:
        self.project_root = Path(project_root).expanduser().resolve()

        if not self.project_root.is_dir():
            raise NotADirectoryError(
                f"Project root is not a directory: {self.project_root}"
            )

        self.parser = get_parser("javascript")

    @property
    def language(self) -> str:
        return "javascript"

    @staticmethod
    def _text(node, source_bytes: bytes) -> str:
        return source_bytes[node.start_byte:node.end_byte].decode(
            "utf-8",
            errors="replace",
        )

    @staticmethod
    def _walk(node):
        """Recursively yield a node and all its descendants."""

        yield node

        for child in node.children:
            yield from JavaScriptAdapter._walk(child)

    def _node_name(self, node, source_bytes: bytes) -> str:
        """Extract a function or class name from a syntax node."""

        name_node = node.child_by_field_name("name")

        if name_node is not None:
            return self._text(name_node, source_bytes)

        return f"anonymous_{node.start_point.row + 1}"

    def _calculate_complexity(self, node) -> int:
        """
        Calculate approximate cyclomatic complexity for one function.

        Starts at one and increments for recognized branch points
        and logical operators.

        Nested function bodies are excluded so their branches do
        not inflate the complexity of the enclosing function.
        """

        complexity = 1

        def visit(current):
            nonlocal complexity

            for child in current.children:

                # A nested function has its own independent
                # complexity calculation.
                if child.type in self.FUNCTION_TYPES:
                    continue

                if child.type in self.BRANCH_TYPES:
                    complexity += 1

                elif child.type == "binary_expression":
                    for token in child.children:
                        if token.type in self.LOGICAL_OPERATORS:
                            complexity += 1

                visit(child)

        visit(node)

        return complexity

    def _extract_symbols(self, root, source_bytes: bytes):
        """Extract JavaScript function and class symbols."""

        symbols = []

        def visit(node, parent_function=None):
            current_function = parent_function

            if node.type in self.FUNCTION_TYPES:
                name = self._node_name(node, source_bytes)

                qualified_name = (
                    f"{parent_function}.{name}"
                    if parent_function
                    else name
                )

                symbols.append(
                    SourceSymbol(
                        name=name,
                        kind="function",
                        qualified_name=qualified_name,
                        line=node.start_point.row + 1,
                        end_line=node.end_point.row + 1,
                        complexity=self._calculate_complexity(node),
                        metadata={
                            "is_async": any(
                                child.type == "async"
                                for child in node.children
                            ),
                            "is_method": (
                                node.type == "method_definition"
                            ),
                            "is_arrow": (
                                node.type == "arrow_function"
                            ),
                        },
                    )
                )

                current_function = qualified_name

            elif node.type in self.CLASS_TYPES:
                name = self._node_name(node, source_bytes)

                symbols.append(
                    SourceSymbol(
                        name=name,
                        kind="class",
                        qualified_name=name,
                        line=node.start_point.row + 1,
                        end_line=node.end_point.row + 1,
                    )
                )

            for child in node.children:
                visit(child, current_function)

        visit(root)

        return symbols

    def _extract_dependencies(self, root, source_bytes: bytes):
        """
        Extract static imports, re-exports, CommonJS requires,
        and literal dynamic imports.
        """

        dependencies = []

        for node in self._walk(root):

            if node.type == "import_statement":
                source = node.child_by_field_name("source")

                if source is not None:
                    target = self._text(
                        source,
                        source_bytes,
                    ).strip("\"'")

                    dependencies.append(
                        DependencyReference(
                            target=target,
                            kind="js_import",
                            line=node.start_point.row + 1,
                            is_code_dependency=True,
                        )
                    )

            elif node.type == "export_statement":
                source = node.child_by_field_name("source")

                if source is not None:
                    target = self._text(
                        source,
                        source_bytes,
                    ).strip("\"'")

                    dependencies.append(
                        DependencyReference(
                            target=target,
                            kind="js_export",
                            line=node.start_point.row + 1,
                            is_code_dependency=True,
                        )
                    )

            elif node.type == "call_expression":
                function = node.child_by_field_name("function")

                if function is None:
                    continue

                arguments = node.child_by_field_name("arguments")

                if (
                    arguments is None
                    or not arguments.named_children
                ):
                    continue

                first_argument = arguments.named_children[0]

                # Dynamic expressions are deliberately ignored.
                if first_argument.type != "string":
                    continue

                target = self._text(
                    first_argument,
                    source_bytes,
                ).strip("\"'")

                if function.type == "identifier":
                    function_name = self._text(
                        function,
                        source_bytes,
                    )

                    if function_name == "require":
                        dependencies.append(
                            DependencyReference(
                                target=target,
                                kind="js_require",
                                line=node.start_point.row + 1,
                                is_code_dependency=True,
                            )
                        )

                elif function.type == "import":
                    dependencies.append(
                        DependencyReference(
                            target=target,
                            kind="js_dynamic_import",
                            line=node.start_point.row + 1,
                            is_code_dependency=True,
                        )
                    )

        return dependencies

    def analyze(self, source: SourceFile) -> FileAnalysis:
        """Parse and analyze a JavaScript source file."""

        if source.language.casefold() != self.language:
            raise ValueError(
                f"JavaScriptAdapter cannot analyze: {source.language}"
            )

        source_bytes = source.source_code.encode("utf-8")

        tree = self.parser.parse(source_bytes)
        root = tree.root_node

        symbols = self._extract_symbols(root, source_bytes)

        dependencies = self._extract_dependencies(
            root,
            source_bytes,
        )

        lines = source.source_code.splitlines()

        function_symbols = [
            symbol
            for symbol in symbols
            if symbol.kind == "function"
        ]

        class_count = sum(
            1
            for symbol in symbols
            if symbol.kind == "class"
        )

        complexities = [
            symbol.complexity
            for symbol in function_symbols
            if (
                isinstance(symbol.complexity, (int, float))
                and not isinstance(symbol.complexity, bool)
            )
        ]

        function_count = len(function_symbols)

        if complexities:
            maximum_complexity = max(complexities)

            average_complexity = (
                sum(complexities) / len(complexities)
            )
        else:
            maximum_complexity = None
            average_complexity = None

        code_dependency_count = sum(
            1
            for dependency in dependencies
            if dependency.is_code_dependency
        )

        return FileAnalysis(
            source=source,
            dependencies=dependencies,
            symbols=symbols,
            metrics={
                "total_lines": len(lines),

                "blank_lines": sum(
                    1
                    for line in lines
                    if not line.strip()
                ),

                "function_count": function_count,

                "class_count": class_count,

                "import_count": code_dependency_count,

                "max_function_complexity": maximum_complexity,

                "average_function_complexity": average_complexity,

                # Retained for compatibility with existing consumers.
                "average_complexity": average_complexity,
            },
            issues=(
                ["JavaScript syntax errors detected."]
                if root.has_error
                else []
            ),
            metadata={
                "language": "javascript",
                "relative_path": source.relative_path,
            },
        )
