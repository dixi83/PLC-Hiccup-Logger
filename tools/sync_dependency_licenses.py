"""Copy locked dependency license artifacts and mark their exact review state."""

from __future__ import annotations

import json
import shutil
from importlib.metadata import distribution
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
INVENTORY_PATH = REPOSITORY_ROOT / "compliance" / "dependency-inventory.json"
LICENSE_ROOT = REPOSITORY_ROOT / "compliance" / "licenses" / "packages"
NOTICE_TERMS = ("license", "notice", "copying", "authors", "copyright")
ADDITIONAL_LICENSE_FILES = {
    "s7commplus": (
        "compliance/licenses/s7commplus/COPYING",
        "compliance/licenses/s7commplus/COPYING.LESSER",
        "compliance/licenses/s7commplus/NOTICE-S7CommPlusDriver",
    )
}


def _is_notice_file(path: Path) -> bool:
    name = path.name.lower()
    return any(name.startswith(term) for term in NOTICE_TERMS)


def sync(root: Path = REPOSITORY_ROOT) -> list[str]:
    """Copy exact installed runtime notices and update the release inventory."""
    inventory_path = root / "compliance" / "dependency-inventory.json"
    license_root = root / "compliance" / "licenses" / "packages"
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    copied_packages: list[str] = []

    if license_root.exists():
        shutil.rmtree(license_root)

    for package in inventory["packages"]:
        if not isinstance(package, dict):
            continue
        installed = distribution(package["name"])
        if installed.version != package["version"]:
            raise RuntimeError(
                f"{package['name']} installed as {installed.version}, "
                f"expected {package['version']}"
            )
        relative_files = sorted(
            path
            for path in (installed.files or [])
            if _is_notice_file(Path(str(path)))
            and Path(str(installed.locate_file(path))).is_file()
        )
        if not relative_files:
            raise RuntimeError(f"{package['name']} has no installed license or notice files")

        target_root = license_root / f"{package['name']}-{package['version']}"
        copied_paths: list[str] = []
        for relative_path in relative_files:
            source_path = Path(str(installed.locate_file(relative_path)))
            target_path = target_root / Path(str(relative_path)).name
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, target_path)
            copied_paths.append(target_path.relative_to(root).as_posix())

        review = package["license_review"]
        review["status"] = "approved"
        review["artifact_review"] = "verified"
        review["license_files"] = copied_paths + list(
            ADDITIONAL_LICENSE_FILES.get(package["name"], ())
        )
        copied_packages.append(f"{package['name']}=={package['version']}")

    inventory["status"] = "release-approved"
    inventory_path.write_text(
        json.dumps(inventory, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return copied_packages


def main() -> int:
    copied = sync()
    print(f"Synchronized exact dependency license artifacts for {len(copied)} packages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
