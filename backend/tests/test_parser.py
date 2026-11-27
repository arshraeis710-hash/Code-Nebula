
from pathlib import Path

import pytest

from backend.app.engine.parser import parse_python_file


def test_extracts_imports(tmp_path: Path):

    source = tmp_path / "models.py"

    source.write_text(
        """
import os
import numpy as np
from .utils import helper as h
from pathlib import Path
"""
    )

    result = parse_python_file(source, tmp_path)

    assert len(result.imports) == 4

    assert result.imports[0].module == "os"
    assert result.imports[1].aliases == ("np",)

    assert result.imports[2].module == "utils"
    assert result.imports[2].level == 1
    assert result.imports[2].names == ("helper",)


def test_extracts_classes_functions_and_methods(tmp_path: Path):

    source = tmp_path / "service.py"

    source.write_text(
        """
def standalone(value):
    return value


class Service(Base):

    def run(self, value):
        return value

    async def fetch(self, item):
        return item
"""
    )

    result = parse_python_file(source, tmp_path)

    assert len(result.classes) == 1
    assert result.classes[0].name == "Service"
    assert result.classes[0].bases == ("Base",)

    standalone = next(
        function
        for function in result.functions
        if function.name == "standalone"
    )

    run = next(
        function
        for function in result.functions
        if function.name == "run"
    )

    fetch = next(
        function
        for function in result.functions
        if function.name == "fetch"
    )

    assert not standalone.is_method
    assert run.is_method
    assert fetch.is_async


def test_extracts_nested_functions(tmp_path: Path):

    source = tmp_path / "nested.py"

    source.write_text(
        """
def outer():

    def inner():
        return 10

    return inner()
"""
    )

    result = parse_python_file(source, tmp_path)

    outer = next(
        function
        for function in result.functions
        if function.name == "outer"
    )

    inner = next(
        function
        for function in result.functions
        if function.name == "inner"
    )

    assert not outer.is_nested
    assert inner.is_nested
    assert inner.qualified_name == "outer.inner"


def test_resolves_module_names_for_packages(tmp_path: Path):

    package = tmp_path / "models"
    package.mkdir()

    source = package / "__init__.py"
    source.write_text("")

    result = parse_python_file(source, tmp_path)

    assert result.module_name == "models"
    assert result.path == "models/__init__.py"


def test_reports_syntax_errors(tmp_path: Path):

    source = tmp_path / "broken.py"

    source.write_text(
        """
def broken(
    print("invalid")
"""
    )

    with pytest.raises(SyntaxError):
        parse_python_file(source, tmp_path)
