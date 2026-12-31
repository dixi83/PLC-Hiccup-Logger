import json
from pathlib import Path

from tools.check_release_readiness import validate_repository


def _copy_release_files(source: Path, target: Path) -> None:
    for relative_path in (
        "pyproject.toml",
        "LICENSE-DRAFT.md",
        "THIRD_PARTY_NOTICES.md",
        "compliance/dependency-inventory.json",
    ):
        destination = target / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((source / relative_path).read_bytes())


def test_current_repository_fails_closed_without_legal_approval(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    _copy_release_files(root, tmp_path)

    errors = validate_repository(tmp_path, "v0.1.0-pre.1", approved=False)

    assert "S7_LOGGER_RELEASE_APPROVAL is not set to true" in errors
    assert any("inventory is not marked release-approved" in error for error in errors)


def test_approved_runtime_review_is_required(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    _copy_release_files(root, tmp_path)
    inventory_path = tmp_path / "compliance" / "dependency-inventory.json"
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    inventory["status"] = "release-approved"
    for package in inventory["packages"]:
        if package["scope"].startswith("runtime"):
            package["license_review"]["status"] = "approved"
            package["license_review"]["artifact_review"] = "verified"
    inventory_path.write_text(json.dumps(inventory), encoding="utf-8")

    errors = validate_repository(tmp_path, "v0.1.0-pre.1", approved=True)

    assert not any("runtime dependency review is incomplete" in error for error in errors)
    assert any("application license still contains" in error for error in errors)
