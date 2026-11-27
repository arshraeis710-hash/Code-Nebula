
import re
from pathlib import Path

from tree_sitter_language_pack import get_parser

from backend.app.engine.adapters.base import BaseLanguageAdapter
from backend.app.engine.source_models import (
    DependencyReference,
    FileAnalysis,
    SourceFile,
    SourceSymbol,
)


class CSSAdapter(BaseLanguageAdapter):
    """Analyzes CSS stylesheets using Tree-sitter."""

    def __init__(self, project_root: str | Path) -> None:
        self.project_root = Path(project_root).expanduser().resolve()

        if not self.project_root.is_dir():
            raise NotADirectoryError(
                f"Project root is not a directory: {self.project_root}"
            )

        self.parser = get_parser("css")

    @property
    def language(self) -> str:
        return "css"

    @staticmethod
    def _text(node, source_bytes: bytes) -> str:
        return source_bytes[node.start_byte:node.end_byte].decode(
            "utf-8", errors="replace"
        )

    @staticmethod
    def _walk(node):
        yield node

        for child in node.children:
            yield from CSSAdapter._walk(child)

    @staticmethod
    def _clean_reference(value: str) -> str:
        value = value.strip().strip("\"'")

        if value.casefold().startswith("url(") and value.endswith(")"):
            value = value[4:-1].strip().strip("\"'")

        return value

    def _extract_dependencies(self, root, source_bytes: bytes):
        dependencies = []
        seen = set()

        for node in self._walk(root):
            node_text = self._text(node, source_bytes).strip()

            if node.type == "import_statement" or (
                node.type == "at_rule"
                and node_text.casefold().startswith("@import")
            ):
                match = re.search(
                    r"""@import\s+(?:url\(\s*)?["']?([^"'()\s;]+)""",
                    node_text,
                    re.IGNORECASE,
                )

                if match:
                    target = self._clean_reference(match.group(1))

                    key = ("css_import", target)

                    if target and key not in seen:
                        dependencies.append(
                            DependencyReference(
                                target=target,
                                kind="css_import",
                                line=node.start_point.row + 1,
                                is_code_dependency=True,
                            )
                        )
                        seen.add(key)

            if node.type in {"function_value", "call_expression"}:
                if not node_text.casefold().startswith("url("):
                    continue

                match = re.search(
                    r"""url\(\s*["']?([^"'()]+?)["']?\s*\)""",
                    node_text,
                    re.IGNORECASE,
                )

                if match:
                    target = self._clean_reference(match.group(1))
                    key = ("resource_reference", target)

                    if target and key not in seen:
                        dependencies.append(
                            DependencyReference(
                                target=target,
                                kind="resource_reference",
                                line=node.start_point.row + 1,
                                is_code_dependency=False,
                            )
                        )
                        seen.add(key)

        return dependencies

    def _extract_symbols(self, root, source_bytes: bytes):
        symbols = []

        for node in self._walk(root):
            if node.type != "rule_set":
                continue

            selectors_node = next(
                (
                    child
                    for child in node.children
                    if child.type == "selectors"
                ),
                None,
            )

            if selectors_node is None:
                continue

            selector_text = self._text(
                selectors_node, source_bytes
            ).strip()

            if not selector_text:
                continue

            symbols.append(
                SourceSymbol(
                    name=selector_text,
                    kind="css_rule",
                    qualified_name=selector_text,
                    line=node.start_point.row + 1,
                    end_line=node.end_point.row + 1,
                    metadata={
                        "selector_count": len(
                            [
                                item for item in selector_text.split(",")
                                if item.strip()
                            ]
                        ),
                    },
                )
            )

        return symbols

    def analyze(self, source: SourceFile) -> FileAnalysis:
        if source.language.casefold() != self.language:
            raise ValueError(
                f"CSSAdapter cannot analyze: {source.language}"
            )

        source_bytes = source.source_code.encode("utf-8")
        tree = self.parser.parse(source_bytes)
        root = tree.root_node

        symbols = self._extract_symbols(root, source_bytes)
        dependencies = self._extract_dependencies(root, source_bytes)

        nodes = list(self._walk(root))

        lines = source.source_code.splitlines()

        declaration_count = sum(
            1 for node in nodes
            if node.type == "declaration"
        )

        class_selector_count = sum(
            1 for node in nodes
            if node.type == "class_selector"
        )

        id_selector_count = sum(
            1 for node in nodes
            if node.type == "id_selector"
        )

        at_rule_count = sum(
            1 for node in nodes
            if node.type in {
                "at_rule",
                "media_statement",
                "supports_statement",
                "charset_statement",
                "namespace_statement",
            }
        )

        return FileAnalysis(
            source=source,
            dependencies=dependencies,
            symbols=symbols,
            metrics={
                "total_lines": len(lines),
                "blank_lines": sum(
                    1 for line in lines if not line.strip()
                ),
                "rule_count": len(symbols),
                "selector_count": sum(
                    symbol.metadata.get("selector_count", 0)
                    for symbol in symbols
                ),
                "declaration_count": declaration_count,
                "class_selector_count": class_selector_count,
                "id_selector_count": id_selector_count,
                "at_rule_count": at_rule_count,
                "import_count": sum(
                    1 for dependency in dependencies
                    if dependency.kind == "css_import"
                ),
                "resource_reference_count": sum(
                    1 for dependency in dependencies
                    if not dependency.is_code_dependency
                ),
            },
            issues=(
                ["CSS syntax errors detected."]
                if root.has_error
                else []
            ),
            metadata={
                "language": "css",
                "relative_path": source.relative_path,
            },
        )
