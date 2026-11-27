
from pathlib import Path

from backend.app.engine.parser import parse_python_file
from backend.app.engine.metrics import calculate_module_metrics


def analyze_source(
    tmp_path: Path,
    source_code: str,
):
    source = tmp_path / "example.py"
    source.write_text(source_code)

    parsed = parse_python_file(source, tmp_path)

    return calculate_module_metrics(parsed)


def test_calculates_source_line_metrics(tmp_path: Path):

    source_code = (
        "# module comment\n"
        "\n"
        "import os  # inline comment\n"
        "\n"
        "def calculate(value):\n"
        "    # function comment\n"
        "    if value and value > 0:\n"
        "        return value\n"
        "    return 0\n"
    )

    result = analyze_source(tmp_path, source_code)

    assert result.total_lines == 9
    assert result.code_lines == 5
    assert result.comment_lines == 2
    assert result.blank_lines == 2

    assert result.import_statements == 1
    assert result.imported_names == 1


def test_calculates_function_complexity(tmp_path: Path):

    source_code = (
        "def calculate(value):\n"
        "    if value and value > 0:\n"
        "        return value\n"
        "    return 0\n"
    )

    result = analyze_source(tmp_path, source_code)

    function = result.function_metrics[0]

    # Base 1 + if 1 + and 1.
    assert function.cyclomatic_complexity == 3

    assert function.argument_count == 1
    assert result.function_count == 1
    assert result.average_function_complexity == 3.0
    assert result.max_function_complexity == 3


def test_nested_function_complexity_is_separate(tmp_path: Path):

    source_code = (
        "def outer():\n"
        "    def inner(value):\n"
        "        if value:\n"
        "            return 1\n"
        "        return 0\n"
        "    return inner(1)\n"
    )

    result = analyze_source(tmp_path, source_code)

    outer = next(
        metric
        for metric in result.function_metrics
        if metric.name == "outer"
    )

    inner = next(
        metric
        for metric in result.function_metrics
        if metric.name == "inner"
    )

    assert outer.cyclomatic_complexity == 1
    assert inner.cyclomatic_complexity == 2
    assert inner.is_nested


def test_counts_loops_and_comprehensions(tmp_path: Path):

    source_code = (
        "def process(items, enabled):\n"
        "    for item in items:\n"
        "        if enabled and item:\n"
        "            print(item)\n"
        "    return [item for item in items if item]\n"
    )

    result = analyze_source(tmp_path, source_code)

    function = result.function_metrics[0]

    # Base 1
    # + for 1
    # + if 1
    # + and 1
    # + comprehension generator 1
    # + comprehension filter 1
    assert function.cyclomatic_complexity == 6


def test_module_complexity_excludes_function_bodies(tmp_path: Path):

    source_code = (
        "if True:\n"
        "    value = 1\n"
        "\n"
        "def calculate(value):\n"
        "    if value:\n"
        "        return value\n"
        "    return 0\n"
    )

    result = analyze_source(tmp_path, source_code)

    assert result.module_complexity == 2

    assert (
        result.function_metrics[0].cyclomatic_complexity
        == 2
    )


def test_handles_modules_without_functions(tmp_path: Path):

    source_code = "value = 10\n"

    result = analyze_source(tmp_path, source_code)

    assert result.function_count == 0
    assert result.class_count == 0

    assert result.average_function_complexity == 0.0
    assert result.max_function_complexity == 0
    assert result.total_function_complexity == 0
