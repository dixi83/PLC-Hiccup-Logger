"""Reject write-capable PLC APIs and protocol imports outside adapter modules."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

FORBIDDEN_API_NAMES = frozenset(
    {
        "clock_set",
        "copy_ram_to_rom",
        "db_fill",
        "db_write",
        "db_write_multi",
        "delete_block",
        "download",
        "force",
        "plc_start",
        "plc_stop",
        "set_block",
        "set_clock",
        "set_plc_datetime",
        "set_time",
        "upload",
        "write_area",
        "write_block",
        "write_clock",
        "write_tag",
        "write_tags",
        "write_value",
        "write_values",
        "write_var",
    }
)
PLC_CONTEXT_API_NAMES = frozenset({"force", "reset", "start", "stop"})
PLC_LIBRARY_IMPORTS = ("s7", "s7commplus", "snap7")
DYNAMIC_ACCESS_NAMES = frozenset({"getattr", "setattr"})


@dataclass(frozen=True, order=True)
class SafetyViolation:
    path: Path
    line: int
    column: int
    rule: str
    message: str

    def format(self) -> str:
        location = f"{self.path}:{self.line}:{self.column}"
        return f"{location}: {self.rule}: {self.message}"


def is_plc_module(path: Path) -> bool:
    parts = path.parts
    for index in range(len(parts) - 2):
        if parts[index : index + 3] == ("src", "s7_logger", "plc"):
            return True
    return False


def _is_plc_library(module: str | None) -> bool:
    if module is None:
        return False
    return (
        module == PLC_LIBRARY_IMPORTS[0]
        or module.startswith(tuple(f"{name}." for name in PLC_LIBRARY_IMPORTS))
        or module in PLC_LIBRARY_IMPORTS
    )


def scan_source(source: str, path: Path) -> list[SafetyViolation]:
    """Scan one Python source string using its repository-relative *path*."""
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as error:
        return [
            SafetyViolation(
                path=path,
                line=error.lineno or 1,
                column=error.offset or 1,
                rule="syntax-error",
                message=error.msg,
            )
        ]

    violations: list[SafetyViolation] = []
    inside_plc_module = is_plc_module(path)

    def add_violation(node: ast.AST, rule: str, message: str) -> None:
        violations.append(
            SafetyViolation(
                path=path,
                line=getattr(node, "lineno", 1),
                column=getattr(node, "col_offset", 0) + 1,
                rule=rule,
                message=message,
            )
        )

    for node in ast.walk(tree):
        imported_module: str | None = None
        imported_names: list[str] = []
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _is_plc_library(alias.name):
                    imported_module = alias.name
        elif isinstance(node, ast.ImportFrom):
            imported_module = node.module
            imported_names = [alias.name for alias in node.names]

        if _is_plc_library(imported_module) and not inside_plc_module:
            add_violation(
                node,
                "plc-import-boundary",
                f"PLC library {imported_module!r} may only be imported in src/s7_logger/plc/",
            )

        for imported_name in imported_names:
            if imported_name in FORBIDDEN_API_NAMES:
                add_violation(
                    node,
                    "forbidden-api-import",
                    f"import of PLC write/control API {imported_name!r} is prohibited",
                )

        accessed_name: str | None = None
        if isinstance(node, ast.Attribute):
            accessed_name = node.attr
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            accessed_name = node.name
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            accessed_name = node.func.id

        if accessed_name in FORBIDDEN_API_NAMES:
            add_violation(
                node,
                "forbidden-api-access",
                f"use of PLC write/control API {accessed_name!r} is prohibited",
            )
        elif inside_plc_module and accessed_name in PLC_CONTEXT_API_NAMES:
            add_violation(
                node,
                "forbidden-plc-context-api",
                f"use of state-changing API {accessed_name!r} in PLC adapter code is prohibited",
            )

        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in DYNAMIC_ACCESS_NAMES
        ):
            for argument in node.args:
                if (
                    isinstance(argument, ast.Constant)
                    and isinstance(argument.value, str)
                    and argument.value in FORBIDDEN_API_NAMES | PLC_CONTEXT_API_NAMES
                ):
                    add_violation(
                        argument,
                        "forbidden-dynamic-api-access",
                        f"dynamic access to write/control API {argument.value!r} is prohibited",
                    )

    return sorted(violations)


def scan_tree(root: Path) -> list[SafetyViolation]:
    source_root = root / "src"
    if not source_root.is_dir():
        return [
            SafetyViolation(
                path=Path("src"),
                line=1,
                column=1,
                rule="missing-source-tree",
                message="src/ directory does not exist",
            )
        ]

    violations: list[SafetyViolation] = []
    for path in sorted(source_root.rglob("*.py")):
        relative_path = path.relative_to(root)
        violations.extend(scan_source(path.read_text(encoding="utf-8"), relative_path))
    return sorted(violations)


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    violations = scan_tree(root)
    if violations:
        print("PLC read-only source check failed:")
        for violation in violations:
            print(f"- {violation.format()}")
        return 1
    print("PLC read-only source check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
