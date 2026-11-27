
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


class HTMLAdapter(BaseLanguageAdapter):
    """Analyzes HTML documents using Tree-sitter."""

    RESOURCE_ATTRIBUTES = {
        "src",
        "poster",
        "data",
    }

    def __init__(self, project_root: str | Path) -> None:
        self.project_root = Path(project_root).expanduser().resolve()

        if not self.project_root.is_dir():
            raise NotADirectoryError(
                f"Project root is not a directory: {self.project_root}"
            )

        self.parser = get_parser("html")

    @property
    def language(self) -> str:
        return "html"

    @staticmethod
    def _text(node, source_bytes: bytes) -> str:
        return source_bytes[node.start_byte:node.end_byte].decode(
            "utf-8", errors="replace"
        )

    @staticmethod
    def _walk(node):
        yield node

        for child in node.children:
            yield from HTMLAdapter._walk(child)

    @staticmethod
    def _attributes(node, source_bytes: bytes) -> dict[str, str]:
        attributes = {}

        for child in node.children:
            if child.type != "attribute":
                continue

            raw = HTMLAdapter._text(child, source_bytes)

            match = re.match(
                r"""([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?""",
                raw,
            )

            if not match:
                continue

            name = match.group(1).casefold()
            value = next(
                (
                    group for group in match.groups()[1:]
                    if group is not None
                ),
                "",
            )

            attributes[name] = value

        return attributes

    @staticmethod
    def _clean_reference(value: str) -> str:
        return value.strip().strip("\"'")

    def _extract_dependencies(self, root, source_bytes: bytes):
        dependencies = []
        seen = set()

        for node in self._walk(root):
            if node.type != "element":
                continue

            tag_node = next(
                (
                    child for child in node.children
                    if child.type == "start_tag"
                ),
                None,
            )

            if tag_node is None:
                continue

            tag_text = self._text(tag_node, source_bytes)

            tag_match = re.match(
                r"<\s*([a-zA-Z][a-zA-Z0-9:-]*)",
                tag_text,
            )

            if not tag_match:
                continue

            tag_name = tag_match.group(1).casefold()
            attributes = self._attributes(tag_node, source_bytes)

            references = []

            if tag_name == "script" and attributes.get("src"):
                references.append(
                    (
                        attributes["src"],
                        "html_script",
                        True,
                    )
                )

            elif tag_name == "link" and attributes.get("href"):
                rel = attributes.get("rel", "").casefold().split()

                if "stylesheet" in rel:
                    references.append(
                        (
                            attributes["href"],
                            "html_stylesheet",
                            True,
                        )
                    )
                else:
                    references.append(
                        (
                            attributes["href"],
                            "resource_reference",
                            False,
                        )
                    )

            elif tag_name == "img":
                for attribute in ("src", "srcset"):
                    if attributes.get(attribute):
                        references.append(
                            (
                                attributes[attribute],
                                "resource_reference",
                                False,
                            )
                        )

            else:
                for attribute in self.RESOURCE_ATTRIBUTES:
                    if attributes.get(attribute):
                        references.append(
                            (
                                attributes[attribute],
                                "resource_reference",
                                False,
                            )
                        )

            for target, kind, is_code_dependency in references:
                target = self._clean_reference(target)

                if not target:
                    continue

                key = (kind, target)

                if key in seen:
                    continue

                dependencies.append(
                    DependencyReference(
                        target=target,
                        kind=kind,
                        line=node.start_point.row + 1,
                        is_code_dependency=is_code_dependency,
                    )
                )

                seen.add(key)

        return dependencies

    def _extract_symbols(self, root, source_bytes: bytes):
        symbols = []

        for node in self._walk(root):
            if node.type != "element":
                continue

            tag_node = next(
                (
                    child for child in node.children
                    if child.type == "start_tag"
                ),
                None,
            )

            if tag_node is None:
                continue

            tag_text = self._text(tag_node, source_bytes)

            match = re.match(
                r"<\s*([a-zA-Z][a-zA-Z0-9:-]*)",
                tag_text,
            )

            if not match:
                continue

            tag_name = match.group(1).casefold()
            attributes = self._attributes(tag_node, source_bytes)

            symbols.append(
                SourceSymbol(
                    name=tag_name,
                    kind="html_element",
                    qualified_name=tag_name,
                    line=node.start_point.row + 1,
                    end_line=node.end_point.row + 1,
                    metadata={
                        "id": attributes.get("id"),
                        "classes": attributes.get(
                            "class", ""
                        ).split(),
                        "attributes": list(attributes.keys()),
                    },
                )
            )

        return symbols

    def analyze(self, source: SourceFile) -> FileAnalysis:
        if source.language.casefold() != self.language:
            raise ValueError(
                f"HTMLAdapter cannot analyze: {source.language}"
            )

        source_bytes = source.source_code.encode("utf-8")
        tree = self.parser.parse(source_bytes)
        root = tree.root_node

        symbols = self._extract_symbols(root, source_bytes)
        dependencies = self._extract_dependencies(root, source_bytes)

        lines = source.source_code.splitlines()

        element_counts = {}

        for symbol in symbols:
            element_counts[symbol.name] = (
                element_counts.get(symbol.name, 0) + 1
            )

        ids = [
            symbol.metadata["id"]
            for symbol in symbols
            if symbol.metadata.get("id")
        ]

        classes = {
            class_name
            for symbol in symbols
            for class_name in symbol.metadata.get("classes", [])
        }

        form_count = element_counts.get("form", 0)
        script_count = element_counts.get("script", 0)
        link_count = element_counts.get("link", 0)

        return FileAnalysis(
            source=source,
            dependencies=dependencies,
            symbols=symbols,
            metrics={
                "total_lines": len(lines),
                "blank_lines": sum(
                    1 for line in lines if not line.strip()
                ),
                "element_count": len(symbols),
                "unique_element_types": len(element_counts),
                "unique_ids": len(set(ids)),
                "duplicate_ids": len(ids) - len(set(ids)),
                "unique_classes": len(classes),
                "form_count": form_count,
                "script_element_count": script_count,
                "link_element_count": link_count,
                "script_dependency_count": sum(
                    1 for dep in dependencies
                    if dep.kind == "html_script"
                ),
                "stylesheet_dependency_count": sum(
                    1 for dep in dependencies
                    if dep.kind == "html_stylesheet"
                ),
                "resource_reference_count": sum(
                    1 for dep in dependencies
                    if not dep.is_code_dependency
                ),
            },
            issues=(
                ["HTML syntax errors detected."]
                if root.has_error
                else []
            ),
            metadata={
                "language": "html",
                "relative_path": source.relative_path,
                "element_counts": element_counts,
            },
        )
