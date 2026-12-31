# CycloneDX SBOM

`plc-hiccup-logger.cdx.json` is generated deterministically from `uv.lock` and the reviewed
dependency inventory:

```bash
uv run python -m tools.generate_sbom
uv run python -m tools.check_dependency_governance
```

The SBOM records exact locked versions, PyPI package URLs, sdist SHA-256 hashes, dependency scope,
and approved artifact-review state. It is the dependency inventory for the exact lock used by the
release candidate.
