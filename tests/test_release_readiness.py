import json
from pathlib import Path

from tools.check_release_readiness import is_release_approved, validate_repository


def _copy_release_files(source: Path, target: Path) -> None:
    for relative_path in (
        "pyproject.toml",
        "LICENSE",
        "NOTICE",
        "THIRD_PARTY_NOTICES.md",
        "compliance/dependency-inventory.json",
    ):
        destination = target / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((source / relative_path).read_bytes())


def test_current_repository_fails_closed_without_manual_approval(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    _copy_release_files(root, tmp_path)

    errors = validate_repository(tmp_path, "v0.1.0-pre.1", approved=False)

    assert "S7_LOGGER_RELEASE_APPROVAL is not set to true" in errors
    assert errors == ["S7_LOGGER_RELEASE_APPROVAL is not set to true"]


def test_release_approval_requires_exact_true_value() -> None:
    assert is_release_approved("true")
    assert not is_release_approved("")
    assert not is_release_approved("TRUE")
    assert not is_release_approved("True")
    assert not is_release_approved("false")
    assert not is_release_approved("1")


def test_release_workflow_uses_the_release_approval_variable() -> None:
    workflow_path = (
        Path(__file__).resolve().parents[1] / ".github" / "workflows" / "publish-release.yml"
    )
    workflow = workflow_path.read_text(encoding="utf-8")

    expected_mapping = (
        "S7_LOGGER_RELEASE_APPROVAL: ${{ vars.S7_LOGGER_RELEASE_APPROVAL }}"
    )
    assert expected_mapping in workflow
    assert "RELEASE_MANUAL_APPROVAL" not in workflow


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
    assert not any("LICENSE" in error or "NOTICE" in error for error in errors)


def test_application_license_uses_complete_named_terms() -> None:
    root = Path(__file__).resolve().parents[1]
    license_text = (root / "LICENSE").read_text(encoding="utf-8")
    notice_text = (root / "NOTICE").read_text(encoding="utf-8")
    ui_text = (root / "src" / "s7_logger" / "api" / "index.html").read_text(encoding="utf-8")

    for section in [f"{number}." for number in range(1, 10)]:
        assert section in license_text
    assert "END OF TERMS AND CONDITIONS" in license_text
    assert "“Commons Clause” License Condition v1.0" in license_text
    normalized_license = " ".join(license_text.split())
    assert (
        '“Sell” means practicing any or all of the rights granted to you under the License'
        in normalized_license
    )
    assert "Software: PLC-Hiccup-Logger" in license_text
    assert "License: Apache License 2.0" in license_text
    assert "Licensor: Dixi83" in license_text
    assert "https://github.com/dixi83/PLC-Hiccup-Logger" in notice_text
    assert "About / Licenses" in ui_text
    assert 'href="/license"' in ui_text
    assert 'href="/notice"' in ui_text
    assert 'href="/third-party-notices"' in ui_text
