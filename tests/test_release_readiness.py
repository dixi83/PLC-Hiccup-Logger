import json
from pathlib import Path

from tools.check_release_readiness import validate_repository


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


def test_release_accepts_only_valid_version_tags(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    _copy_release_files(root, tmp_path)

    assert validate_repository(tmp_path, "v0.1.0-pre.1") == []
    assert validate_repository(tmp_path, "v0.1.0") == []

    assert validate_repository(tmp_path, "0.1.0") == ["invalid release tag: '0.1.0'"]
    assert validate_repository(tmp_path, "v0.1") == ["invalid release tag: 'v0.1'"]
    assert validate_repository(tmp_path, "v0.1.0-beta.1") == [
        "invalid release tag: 'v0.1.0-beta.1'"
    ]


def test_release_validation_creates_secret_relative_to_release_compose() -> None:
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github" / "workflows" / "publish-release.yml").read_text(
        encoding="utf-8"
    )

    assert "mkdir -p deploy/secrets" in workflow
    assert "base64 > deploy/secrets/plc-credential-master-key" in workflow
    assert "base64 > secrets/plc-credential-master-key" not in workflow


def test_release_workflow_supports_existing_tag_dispatch_without_private_patch() -> None:
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github" / "workflows" / "publish-release.yml").read_text(
        encoding="utf-8"
    )

    assert "workflow_dispatch:" in workflow
    assert "release_tag:" in workflow
    assert "ref: ${{ env.RELEASE_TAG }}" in workflow
    assert "visibility=private" not in workflow
    assert "Keep GHCR package private" not in workflow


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

    errors = validate_repository(tmp_path, "v0.1.0-pre.1")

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
