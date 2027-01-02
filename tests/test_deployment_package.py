import zipfile
from pathlib import Path

from tools.build_deployment_package import build_package


def test_deployment_package_contains_only_deployment_files(tmp_path: Path) -> None:
    archive = build_package("0.1.0-pre.1", f"sha256:{'a' * 64}", tmp_path)

    with zipfile.ZipFile(archive) as package:
        names = package.namelist()
        root = "plc-hiccup-logger-v0.1.0-pre.1-deployment/"
        assert f"{root}compose.release.yaml" in names
        assert f"{root}.env.example" in names
        assert f"{root}README-DEPLOYMENT.md" in names
        assert f"{root}THIRD_PARTY_NOTICES.md" in names
        assert f"{root}LICENSE" in names
        assert f"{root}NOTICE" in names
        assert f"{root}RELEASE-NOTES.md" in names
        assert not any(
            "/src/" in name or "/tests/" in name or "/private/" in name for name in names
        )
        assert not any(name.endswith(".env") for name in names)
        compose = package.read(f"{root}compose.release.yaml").decode()
        assert "ghcr.io/dixi83/plc-hiccup-logger:0.1.0-pre.1" in compose
        guide = package.read(f"{root}README-DEPLOYMENT.md").decode()
        assert "read:packages" not in guide
        assert "Personal Access Token" not in guide
        assert "docker login" not in guide
        assert 'openssl rand -base64 32' in guide
        assert "down --volumes" in guide
        assert "build:" not in compose
        assert "5432:5432" not in compose
        assert ":latest" not in compose


def test_deployment_package_uses_requested_version_everywhere(tmp_path: Path) -> None:
    archive = build_package("0.1.0-pre.2", f"sha256:{'b' * 64}", tmp_path)

    with zipfile.ZipFile(archive) as package:
        root = "plc-hiccup-logger-v0.1.0-pre.2-deployment/"
        compose = package.read(f"{root}compose.release.yaml").decode()
        environment = package.read(f"{root}.env.example").decode()
        guide = package.read(f"{root}README-DEPLOYMENT.md").decode()
        notes = package.read(f"{root}RELEASE-NOTES.md").decode()

        for content in (compose, environment, guide):
            assert "0.1.0-pre.2" in content
            assert "0.1.0-pre.1" not in content
        assert "ghcr.io/dixi83/plc-hiccup-logger:0.1.0-pre.2" in compose
        assert "# PLC-Hiccup-Logger v0.1.0-pre.2" in notes
