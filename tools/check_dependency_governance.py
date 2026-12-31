"""Validate the dependency lock, inventory placeholder, and notice records."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

from tools.generate_sbom import generate as generate_sbom

EXACT_REQUIREMENT = re.compile(
    r"^(?P<name>[A-Za-z0-9_.-]+)(?:\[[^\]]+\])?\s*==\s*(?P<version>[^\s;]+)(?:;.*)?$"
)
NORMALIZE_NAME = re.compile(r"[-_.]+")


def canonicalize_name(name: str) -> str:
    return NORMALIZE_NAME.sub("-", name).lower()


def _load_toml(path: Path) -> dict[str, Any]:
    with path.open("rb") as stream:
        return tomllib.load(stream)


def _load_inventory(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def _requirement_parts(requirement: str) -> tuple[str, str] | None:
    match = EXACT_REQUIREMENT.fullmatch(requirement.strip())
    if match is None:
        return None
    return canonicalize_name(match.group("name")), match.group("version")


def _notice_versions(path: Path) -> dict[str, set[str]]:
    records: dict[str, set[str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        columns = [column.strip() for column in line.strip("|").split("|")]
        if len(columns) < 2 or columns[0] in {"Component", "---"}:
            continue
        if columns[1] == "TBD" or not columns[1]:
            continue
        records.setdefault(canonicalize_name(columns[0]), set()).add(columns[1])
    return records


def validate_repository(root: Path) -> list[str]:
    """Return governance errors for the repository at *root*."""
    errors: list[str] = []
    project = _load_toml(root / "pyproject.toml")
    lock = _load_toml(root / "uv.lock")
    inventory = _load_inventory(root / "compliance" / "dependency-inventory.json")

    project_data = project.get("project")
    if not isinstance(project_data, dict):
        return ["pyproject.toml is missing [project]"]

    runtime_requirements = project_data.get("dependencies", [])
    if not isinstance(runtime_requirements, list):
        return ["project.dependencies must be a list"]

    lock_packages = lock.get("package")
    if not isinstance(lock_packages, list):
        return ["uv.lock is missing package records"]

    locked: dict[str, str] = {}
    for package in lock_packages:
        if not isinstance(package, dict) or package.get("source", {}).get("virtual") == ".":
            continue
        name = package.get("name")
        version = package.get("version")
        if not isinstance(name, str) or not isinstance(version, str):
            errors.append("uv.lock contains a package without an exact name and version")
            continue
        normalized_name = canonicalize_name(name)
        if normalized_name in locked:
            errors.append(f"uv.lock contains duplicate package {name}")
            continue
        locked[normalized_name] = version

    direct_runtime: dict[str, str] = {}
    for requirement in runtime_requirements:
        if not isinstance(requirement, str):
            errors.append("project.dependencies must contain only strings")
            continue
        parts = _requirement_parts(requirement)
        if parts is None:
            errors.append(f"runtime dependency is not exactly pinned with ==: {requirement}")
            continue
        name, version = parts
        direct_runtime[name] = version
        if locked.get(name) != version:
            errors.append(f"runtime dependency {name}=={version} does not match uv.lock")

    inventory_packages = inventory.get("packages")
    if inventory.get("schema_version") != 1:
        errors.append("dependency inventory must use schema_version 1")
    if not isinstance(inventory_packages, list):
        errors.append("dependency inventory is missing packages")
        inventory_packages = []

    inventoried: dict[str, str] = {}
    for package in inventory_packages:
        if not isinstance(package, dict):
            errors.append("dependency inventory contains a non-object package")
            continue
        name = package.get("name")
        version = package.get("version")
        scope = package.get("scope")
        review = package.get("license_review")
        if not isinstance(name, str) or not isinstance(version, str):
            errors.append("dependency inventory package is missing name or version")
            continue
        normalized_name = canonicalize_name(name)
        if normalized_name in inventoried:
            errors.append(f"dependency inventory duplicates {name}")
            continue
        inventoried[normalized_name] = version
        if scope not in {
            "runtime-direct",
            "runtime-transitive",
            "development-direct",
            "development-transitive",
        }:
            errors.append(f"dependency inventory has invalid scope for {name}")
        if not isinstance(review, dict):
            errors.append(f"dependency inventory has invalid legal review status for {name}")
            continue
        if review.get("status") not in {
            "pending",
            "metadata-reviewed",
            "approved",
        }:
            errors.append(f"dependency inventory has invalid legal review status for {name}")
        elif review.get("status") in {"metadata-reviewed", "approved"} and review.get(
            "artifact_review"
        ) not in {"pending", "verified"}:
            errors.append(f"dependency inventory has invalid artifact review for {name}")
        elif review.get("status") == "approved" and review.get("artifact_review") != "verified":
            errors.append(f"approved dependency must have verified artifact review for {name}")
        if review.get("status") == "approved":
            license_files = review.get("license_files")
            if not isinstance(license_files, list) or not license_files:
                errors.append(f"approved dependency has no license files for {name}")
            elif any(
                not isinstance(path, str) or not (root / path).is_file()
                for path in license_files
            ):
                errors.append(f"approved dependency references a missing license file for {name}")

    inventory_status = inventory.get("status")
    if inventory_status not in {"placeholder-not-release-approved", "release-approved"}:
        errors.append("dependency inventory has invalid release status")
    elif inventory_status == "release-approved":
        for package in inventory_packages:
            if (
                isinstance(package, dict)
                and isinstance(package.get("license_review"), dict)
                and package.get("license_review", {}).get("status") != "approved"
            ):
                errors.append(
                    f"release-approved inventory requires approved review for "
                    f"{package.get('name')}"
                )

    if inventoried != locked:
        missing = sorted(set(locked) - set(inventoried))
        extra = sorted(set(inventoried) - set(locked))
        mismatched = sorted(
            name for name in set(locked) & set(inventoried) if locked[name] != inventoried[name]
        )
        if missing:
            errors.append(f"dependency inventory is missing: {', '.join(missing)}")
        if extra:
            errors.append(f"dependency inventory contains unlocked packages: {', '.join(extra)}")
        if mismatched:
            errors.append(f"dependency inventory versions differ: {', '.join(mismatched)}")

    dev_groups = project.get("dependency-groups", {})
    dev_requirements = dev_groups.get("dev", []) if isinstance(dev_groups, dict) else []
    direct_noticed: set[str] = set(direct_runtime)
    for requirement in dev_requirements:
        if not isinstance(requirement, str):
            errors.append("dependency-groups.dev must contain only strings")
            continue
        normalized_name = canonicalize_name(re.split(r"[<>=!~ ;\[]", requirement, maxsplit=1)[0])
        if normalized_name:
            direct_noticed.add(normalized_name)

    notices = _notice_versions(root / "THIRD_PARTY_NOTICES.md")
    for name in sorted(direct_noticed):
        version = direct_runtime.get(name, locked.get(name))
        if version is None or version not in notices.get(name, set()):
            errors.append(
                f"THIRD_PARTY_NOTICES.md is missing exact direct record for {name}=={version}"
            )

    sbom_path = root / "compliance" / "sbom" / "plc-hiccup-logger.cdx.json"
    try:
        sbom = _load_inventory(sbom_path)
    except (OSError, ValueError) as error:
        errors.append(f"unable to load generated SBOM: {error}")
    else:
        expected_sbom = generate_sbom(root)
        if sbom != expected_sbom:
            errors.append("generated SBOM does not exactly match dependency inputs")

    return errors


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    errors = validate_repository(root)
    if errors:
        print("Dependency governance check failed:")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Dependency governance check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
