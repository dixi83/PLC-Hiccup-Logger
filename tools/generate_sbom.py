"""Generate the repository's CycloneDX dependency inventory from uv.lock."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any
from urllib.parse import quote

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SBOM_PATH = REPOSITORY_ROOT / "compliance" / "sbom" / "plc-hiccup-logger.cdx.json"


def _load(path: Path) -> dict[str, Any]:
    if path.suffix == ".toml" or path.name == "uv.lock":
        with path.open("rb") as stream:
            value = tomllib.load(stream)
    else:
        with path.open(encoding="utf-8") as stream:
            value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain an object")
    return value


def _package_hash(package: dict[str, Any]) -> list[dict[str, str]]:
    sdist = package.get("sdist")
    if not isinstance(sdist, dict):
        return []
    digest = sdist.get("hash")
    if not isinstance(digest, str) or not digest.startswith("sha256:"):
        return []
    return [{"alg": "SHA-256", "content": digest.removeprefix("sha256:")}]


def generate(root: Path = REPOSITORY_ROOT) -> dict[str, Any]:
    lock = _load(root / "uv.lock")
    inventory = _load(root / "compliance" / "dependency-inventory.json")
    inventory_records = {
        record["name"]: record for record in inventory["packages"] if isinstance(record, dict)
    }
    components: list[dict[str, Any]] = []
    for package in lock["package"]:
        if package.get("source", {}).get("virtual") == ".":
            continue
        name = package["name"]
        version = package["version"]
        purl = f"pkg:pypi/{quote(name, safe='')}@{quote(version, safe='')}"
        record = inventory_records[name]
        review = record["license_review"]
        component: dict[str, Any] = {
            "type": "library",
            "bom-ref": purl,
            "name": name,
            "version": version,
            "purl": purl,
            "properties": [
                {"name": "plc-hiccup-logger:scope", "value": record["scope"]},
                {
                    "name": "plc-hiccup-logger:license-review",
                    "value": review["status"],
                },
            ],
        }
        hashes = _package_hash(package)
        if hashes:
            component["hashes"] = hashes
        license_name = review.get("license")
        if isinstance(license_name, str):
            component["licenses"] = [{"expression": license_name}]
        components.append(component)
    return {
        "$schema": "http://cyclonedx.org/schema/bom-1.6.schema.json",
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "version": 1,
        "metadata": {
            "component": {
                "type": "application",
                "name": "plc-hiccup-logger",
                "version": "0.1.0",
                "properties": [
                    {
                        "name": "plc-hiccup-logger:project-license",
                        "value": "Apache-2.0 WITH Commons-Clause-1.0",
                    },
                    {
                        "name": "plc-hiccup-logger:project-license-description",
                        "value": "Source Available - Apache 2.0 with Commons Clause 1.0",
                    },
                    {
                        "name": "plc-hiccup-logger:original-source",
                        "value": "https://github.com/dixi83/PLC-Hiccup-Logger",
                    },
                ],
            }
        },
        "components": sorted(components, key=lambda component: str(component["name"])),
    }


def main() -> int:
    SBOM_PATH.parent.mkdir(parents=True, exist_ok=True)
    SBOM_PATH.write_text(
        json.dumps(generate(), indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {SBOM_PATH.relative_to(REPOSITORY_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
