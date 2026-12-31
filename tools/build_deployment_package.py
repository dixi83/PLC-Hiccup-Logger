"""Build the source-free deployment ZIP used by GitHub Releases."""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
VERSION_PATTERN = re.compile(r"^\d+\.\d+\.\d+(?:-pre\.\d+)?$")
IMAGE = "ghcr.io/dixi83/plc-hiccup-logger"


def build_package(version: str, digest: str, output_directory: Path) -> Path:
    """Create a deterministic source-free deployment package."""
    if VERSION_PATTERN.fullmatch(version) is None:
        raise ValueError(f"invalid version: {version!r}")
    if not digest.startswith("sha256:") or len(digest) != 71:
        raise ValueError(f"invalid image digest: {digest!r}")

    package_name = f"plc-hiccup-logger-v{version}-deployment"
    output_directory.mkdir(parents=True, exist_ok=True)
    archive_path = output_directory / f"{package_name}.zip"
    image_reference = f"{IMAGE}:{version}"
    immutable_reference = f"{IMAGE}@{digest}"

    with tempfile.TemporaryDirectory() as temporary_directory:
        package_root = Path(temporary_directory) / package_name
        package_root.mkdir()
        files = {
            "deploy/compose.release.yaml": "compose.release.yaml",
            "deploy/.env.example": ".env.example",
            "deploy/README-DEPLOYMENT.md": "README-DEPLOYMENT.md",
            "THIRD_PARTY_NOTICES.md": "THIRD_PARTY_NOTICES.md",
            "LICENSE": "LICENSE",
            "NOTICE": "NOTICE",
            "compliance/sbom/plc-hiccup-logger.cdx.json": (
                "compliance/sbom/plc-hiccup-logger.cdx.json"
            ),
            "compliance/dependency-inventory.json": "compliance/dependency-inventory.json",
        }
        for source, destination in files.items():
            target = package_root / destination
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPOSITORY_ROOT / source, target)
        shutil.copytree(
            REPOSITORY_ROOT / "compliance" / "licenses",
            package_root / "compliance" / "licenses",
        )

        env_file = package_root / ".env.example"
        env_file.write_text(
            env_file.read_text(encoding="utf-8").replace(
                f"{IMAGE}:0.1.0-pre.1", image_reference
            ),
            encoding="utf-8",
        )
        compose_file = package_root / "compose.release.yaml"
        compose_file.write_text(
            compose_file.read_text(encoding="utf-8").replace(
                f"{IMAGE}:0.1.0-pre.1", image_reference
            ),
            encoding="utf-8",
        )
        (package_root / "IMAGE-REFERENCE.txt").write_text(
            f"{image_reference}\n{immutable_reference}\n", encoding="utf-8"
        )
        release_notes = "\n".join(
            (
                f"# PLC-Hiccup-Logger v{version}",
                "",
                "This is the first testable pre-release. It is not a final production",
                "release or a blanket PLC model/firmware compatibility guarantee.",
                "",
                f"- Image tag: `{image_reference}`",
                f"- Image digest: `{digest}`",
                "- Validated platform: `linux/amd64`",
                "- `linux/arm64` is supported only after a separate successful build and test.",
                "",
                "The image runs the web and poller services; PostgreSQL remains a separate",
                "digest-pinned service. S7-300/400 use classic S7 read operations through",
                "`python-snap7`; S7-1200/1500 use S7CommPlus symbolic access through",
                "`s7commplus`. No PUT/GET fallback or PLC write/control path is included.",
                "",
            )
        )
        (package_root / "RELEASE-NOTES.md").write_text(release_notes, encoding="utf-8")

        with zipfile.ZipFile(
            archive_path, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
        ) as archive:
            for path in sorted(package_root.rglob("*")):
                if not path.is_file():
                    continue
                archive.write(path, path.relative_to(Path(temporary_directory)).as_posix())

    checksum = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    (output_directory / f"{archive_path.name}.sha256").write_text(
        f"{checksum}  {archive_path.name}\n", encoding="utf-8"
    )
    (output_directory / "RELEASE-NOTES.md").write_text(release_notes, encoding="utf-8")
    return archive_path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--digest", required=True)
    parser.add_argument("--output-directory", type=Path, default=Path("dist"))
    arguments = parser.parse_args()
    archive_path = build_package(arguments.version, arguments.digest, arguments.output_directory)
    print(archive_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
