import json
import shutil
from pathlib import Path

import pytest
from tools.check_dependency_governance import validate_repository

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _copy_governance_files(target: Path) -> None:
    for relative_path in (
        "pyproject.toml",
        "uv.lock",
        "THIRD_PARTY_NOTICES.md",
        "compliance/dependency-inventory.json",
        "compliance/sbom/plc-hiccup-logger.cdx.json",
    ):
        destination = target / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPOSITORY_ROOT / relative_path, destination)


def test_repository_governance_baseline_passes() -> None:
    assert validate_repository(REPOSITORY_ROOT) == []


def test_runtime_dependency_artifacts_are_release_approved() -> None:
    inventory = json.loads(
        (REPOSITORY_ROOT / "compliance" / "dependency-inventory.json").read_text(
            encoding="utf-8"
        )
    )

    assert inventory["status"] == "release-approved"
    runtime = [
        package for package in inventory["packages"] if package["scope"].startswith("runtime")
    ]
    assert len(runtime) == 28
    assert len(inventory["packages"]) == 39
    assert all(package["license_review"]["status"] == "approved" for package in runtime)
    assert all(package["license_review"]["artifact_review"] == "verified" for package in runtime)
    assert all(package["license_review"]["license_files"] for package in runtime)
    assert all(
        package["license_review"]["status"] == "approved"
        for package in inventory["packages"]
    )


def test_unpinned_runtime_dependency_is_rejected(tmp_path: Path) -> None:
    _copy_governance_files(tmp_path)
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        pyproject.read_text(encoding="utf-8").replace('"fastapi==0.170.5"', '"fastapi>=0.170.5"'),
        encoding="utf-8",
    )

    errors = validate_repository(tmp_path)

    assert any("not exactly pinned" in error for error in errors)


def test_inventory_must_match_locked_version(tmp_path: Path) -> None:
    _copy_governance_files(tmp_path)
    inventory_path = tmp_path / "compliance" / "dependency-inventory.json"
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    inventory["packages"][0]["version"] = "0.invalid"
    inventory_path.write_text(json.dumps(inventory), encoding="utf-8")

    errors = validate_repository(tmp_path)

    assert any("versions differ" in error for error in errors)


def test_direct_dependency_requires_exact_notice_version(tmp_path: Path) -> None:
    _copy_governance_files(tmp_path)
    notices_path = tmp_path / "THIRD_PARTY_NOTICES.md"
    notices_path.write_text(
        notices_path.read_text(encoding="utf-8").replace("| pytest | 8.4.2 |", "| pytest | TBD |"),
        encoding="utf-8",
    )

    errors = validate_repository(tmp_path)

    assert any("pytest==8.4.2" in error for error in errors)


def test_sbom_components_must_match_lock(tmp_path: Path) -> None:
    _copy_governance_files(tmp_path)
    sbom_path = tmp_path / "compliance" / "sbom" / "plc-hiccup-logger.cdx.json"
    sbom = json.loads(sbom_path.read_text(encoding="utf-8"))
    sbom["components"][0]["version"] = "0.invalid"
    sbom_path.write_text(json.dumps(sbom), encoding="utf-8")

    errors = validate_repository(tmp_path)

    assert any("SBOM does not exactly match" in error for error in errors)


def test_release_approved_inventory_requires_verified_runtime_review(tmp_path: Path) -> None:
    _copy_governance_files(tmp_path)
    inventory_path = tmp_path / "compliance" / "dependency-inventory.json"
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    inventory["status"] = "release-approved"
    inventory["packages"][0]["license_review"]["status"] = "metadata-reviewed"
    inventory["packages"][0]["license_review"]["artifact_review"] = "pending"
    inventory_path.write_text(json.dumps(inventory), encoding="utf-8")

    errors = validate_repository(tmp_path)

    assert any(
        "release-approved inventory requires approved review" in error
        for error in errors
    )


@pytest.mark.parametrize("invalid_scope", ["runtime", "transitive", "", None])
def test_inventory_rejects_invalid_scope(tmp_path: Path, invalid_scope: object) -> None:
    _copy_governance_files(tmp_path)
    inventory_path = tmp_path / "compliance" / "dependency-inventory.json"
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    inventory["packages"][0]["scope"] = invalid_scope
    inventory_path.write_text(json.dumps(inventory), encoding="utf-8")

    errors = validate_repository(tmp_path)

    assert any("invalid scope" in error for error in errors)
