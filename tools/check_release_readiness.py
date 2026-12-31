"""Fail closed unless finalized licensing and manual release approval are complete."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
VERSION_PATTERN = re.compile(r"^v(?P<version>\d+\.\d+\.\d+(?:-pre\.\d+)?)$")


def is_release_approved(value: str) -> bool:
    """Return whether the release approval has the exact required value."""
    return value == "true"


def validate_repository(root: Path, tag: str, approved: bool) -> list[str]:
    """Return release blockers for the repository at *root*."""
    errors: list[str] = []
    match = VERSION_PATTERN.fullmatch(tag)
    if match is None:
        return [f"invalid release tag: {tag!r}"]
    version = match.group("version")

    project_text = (root / "pyproject.toml").read_text(encoding="utf-8")
    base_version = version.partition("-")[0]
    if f'version = "{base_version}"' not in project_text:
        errors.append(
            f"pyproject.toml version does not match the release base version {base_version}"
        )

    inventory = json.loads(
        (root / "compliance" / "dependency-inventory.json").read_text(encoding="utf-8")
    )
    if inventory.get("status") != "release-approved":
        errors.append("dependency inventory is not marked release-approved")
    for package in inventory.get("packages", []):
        review = package.get("license_review", {})
        if review.get("status") != "approved" or review.get("artifact_review") != "verified":
            errors.append(f"runtime dependency review is incomplete: {package.get('name')}")

    notices = (root / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    if "review pending" in notices.lower() or "notices remain pending" in notices.lower():
        errors.append("THIRD_PARTY_NOTICES.md still contains pending review statements")

    try:
        license_text = (root / "LICENSE").read_text(encoding="utf-8")
    except OSError:
        errors.append("LICENSE is missing")
        license_text = ""
    required_license_text = (
        "Apache License\nVersion 2.0, January 2004",
        "“Commons Clause” License Condition v1.0",
        "Software: PLC-Hiccup-Logger",
        "License: Apache License 2.0",
        "Licensor: Dixi83",
        "https://github.com/dixi83/PLC-Hiccup-Logger",
    )
    for required in required_license_text:
        if required not in license_text:
            errors.append(f"LICENSE is missing {required!r}")

    try:
        notice_text = (root / "NOTICE").read_text(encoding="utf-8")
    except OSError:
        errors.append("NOTICE is missing")
        notice_text = ""
    if "Original source:" not in notice_text or (
        "https://github.com/dixi83/PLC-Hiccup-Logger" not in notice_text
    ):
        errors.append("NOTICE does not preserve the original source")

    if not approved:
        errors.append("S7_LOGGER_RELEASE_APPROVAL is not set to true")
    return errors


def main() -> int:
    tag = os.environ.get("S7_LOGGER_RELEASE_TAG", "")
    approved = is_release_approved(os.environ.get("S7_LOGGER_RELEASE_APPROVAL", ""))
    errors = validate_repository(REPOSITORY_ROOT, tag, approved)
    if errors:
        print("Release readiness check failed:")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Release readiness check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
