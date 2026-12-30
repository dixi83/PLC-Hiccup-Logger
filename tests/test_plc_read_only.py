from pathlib import Path

import pytest
from tools.check_plc_read_only import SafetyViolation, scan_source, scan_tree

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "plc_safety"


def _fixture_source(name: str) -> str:
    return (FIXTURE_ROOT / name).read_text(encoding="utf-8")


def _rules(violations: list[SafetyViolation]) -> set[str]:
    return {violation.rule for violation in violations}


def test_repository_contains_no_plc_safety_violations() -> None:
    assert scan_tree(REPOSITORY_ROOT) == []


def test_read_only_client_call_is_allowed() -> None:
    violations = scan_source(
        _fixture_source("allowed_read.fixture"),
        Path("src/s7_logger/plc/classic_adapter.py"),
    )

    assert violations == []


@pytest.mark.parametrize(
    ("fixture_name", "expected_rule"),
    [
        ("forbidden_write.fixture", "forbidden-api-access"),
        ("forbidden_admin.fixture", "forbidden-plc-context-api"),
        ("forbidden_dynamic.fixture", "forbidden-dynamic-api-access"),
        ("forbidden_import.fixture", "plc-import-boundary"),
    ],
)
def test_forbidden_plc_patterns_are_rejected(fixture_name: str, expected_rule: str) -> None:
    relative_path = Path("src/s7_logger/plc/test_adapter.py")
    if fixture_name == "forbidden_import.fixture":
        relative_path = Path("src/s7_logger/api/plc_driver.py")

    violations = scan_source(_fixture_source(fixture_name), relative_path)

    assert expected_rule in _rules(violations)


def test_plc_library_import_is_allowed_only_in_plc_module() -> None:
    source = "from s7commplus import Client\n"

    assert scan_source(source, Path("src/s7_logger/plc/driver.py")) == []
    violations = scan_source(source, Path("src/s7_logger/config/connection.py"))

    assert "plc-import-boundary" in _rules(violations)


def test_generic_logger_stop_is_allowed_outside_plc_modules() -> None:
    violations = scan_source(
        "async def stop_logger(service: object) -> None:\n    await service.stop()\n",
        Path("src/s7_logger/api/logger.py"),
    )

    assert violations == []


def test_syntax_error_is_reported() -> None:
    violations = scan_source("def broken(:\n", Path("src/s7_logger/broken.py"))

    assert "syntax-error" in _rules(violations)
